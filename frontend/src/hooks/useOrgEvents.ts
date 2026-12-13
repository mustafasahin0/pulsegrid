"use client";

/**
 * useOrgEvents — realtime organization event stream over WebSocket.
 *
 * Connects to /api/ws (nginx proxies the upgrade to FastAPI) and
 * reconnects automatically with exponential backoff + jitter. The access
 * JWT is offered as the WebSocket subprotocol (Sec-WebSocket-Protocol
 * header) instead of a ?token= query parameter so it never lands in
 * proxy/backend access logs (issue #79); the backend echoes it back on
 * accept.
 *
 * Close code 1008 no longer means "this token is permanently useless": the
 * backend also ends a healthy stream with 1008 once the token's ``exp``
 * passes mid-stream (issue #184), so the hook renews through the shared
 * single-flight refresh and reconnects with the current credential instead
 * of dead-ending the live feed. A 1008 that survives renewal is final.
 * Every connect re-reads the stored token — capturing it once in the effect
 * closure would keep reconnecting with an already-expired credential.
 */
import { useEffect, useRef, useState } from "react";

import {
  getAccessToken,
  getActiveOrgSlug,
  singleFlightRefresh,
} from "@/lib/api";
import type { IncidentSeverity, IncidentStatus } from "@/lib/types";

export interface EventMonitor {
  id: number;
  name: string;
  url: string;
  method: string;
}

/** V4.1: heartbeat incidents carry this instead of a monitor. */
export interface EventHeartbeat {
  id: number;
  name: string;
}

export interface ConnectedEvent {
  event: "connected";
  org_id: number;
}

export interface CheckCompletedEvent {
  event: "check.completed";
  monitor: EventMonitor;
  status: string;
  latency_ms: number | null;
  status_code: number | null;
  error: string | null;
  timestamp: string;
}

export interface IncidentEventBody {
  id: number;
  title: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  /** Null for V4.1 heartbeat incidents (those carry ``heartbeat``). */
  monitor: EventMonitor | null;
  heartbeat?: EventHeartbeat | null;
}

export interface IncidentOpenedEvent {
  event: "incident.opened";
  incident: IncidentEventBody;
  timestamp: string;
}

export interface IncidentResolvedEvent {
  event: "incident.resolved";
  incident: IncidentEventBody;
  timestamp: string;
}

/** V3.2: emitted when an incident is acknowledged. */
export interface IncidentUpdatedEvent {
  event: "incident.updated";
  incident: IncidentEventBody & {
    acknowledged_at: string;
    acknowledged_by: number;
  };
  timestamp: string;
}

/** V4.1: a heartbeat missed its check-in window. */
export interface HeartbeatDownEvent {
  event: "heartbeat.down";
  heartbeat: EventHeartbeat;
  timestamp: string;
}

/** V4.1: a heartbeat checked in again (down/pending → up transition). */
export interface HeartbeatUpEvent {
  event: "heartbeat.up";
  heartbeat: EventHeartbeat;
  timestamp: string;
}

/** V4.2: an escalation policy advanced to its next step on an incident. */
export interface IncidentEscalatedEvent {
  event: "incident.escalated";
  incident: IncidentEventBody;
  /** 1-based step order that just fired. */
  escalation_step: number;
  timestamp: string;
}

export type OrgEvent =
  | ConnectedEvent
  | CheckCompletedEvent
  | IncidentOpenedEvent
  | IncidentResolvedEvent
  | IncidentUpdatedEvent
  | HeartbeatDownEvent
  | HeartbeatUpEvent
  | IncidentEscalatedEvent;

export interface UseOrgEventsOptions {
  /** Invoked for every frame received (including the initial "connected"). */
  onEvent?: (event: OrgEvent) => void;
  /** When false the hook stays disconnected. */
  enabled?: boolean;
}

export interface UseOrgEventsResult {
  /** True while the socket is open — drives the sidebar "Live" indicator. */
  connected: boolean;
  /** Most recent event received, if any. */
  lastEvent: OrgEvent | null;
}

const BASE_DELAY_MS = 1_000;
const MAX_DELAY_MS = 30_000;
/** Close code the backend uses for a credential it will not stream through:
 *  a bad/expired token at handshake, an org slug the caller is not a member
 *  of, or — as of #184 — a healthy stream whose access token just expired. */
const AUTH_REJECT_CODE = 1008;
/** Bound on renew-and-reconnect attempts per mount. The expiry case needs
 *  one; a rejection that is *not* about expiry (bad slug, revoked member)
 *  survives renewal, and this cap is what stops it turning into a refresh
 *  stampede against POST /auth/refresh. */
const MAX_AUTH_RENEWALS = 2;

function socketUrl(): string {
  // Issue #80: the selected org rides as ?org=<slug> — a slug, not a
  // credential, so the URL stays log-safe under #79's rule. Absent = the
  // backend default (first membership).
  const orgSlug = getActiveOrgSlug();
  const suffix = orgSlug ? `?org=${encodeURIComponent(orgSlug)}` : "";
  const override = process.env.NEXT_PUBLIC_WS_URL;
  if (override) {
    return `${override.replace(/\/$/, "")}/api/ws${suffix}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/api/ws${suffix}`;
}

export function useOrgEvents(
  options: UseOrgEventsOptions = {}
): UseOrgEventsResult {
  const { onEvent, enabled = true } = options;
  const [connected, setConnected] = useState(false);
  const [lastEvent, setLastEvent] = useState<OrgEvent | null>(null);

  // Keep the latest callback without reconnecting on every render.
  const onEventRef = useRef(onEvent);
  useEffect(() => {
    onEventRef.current = onEvent;
  });

  useEffect(() => {
    if (!enabled || typeof window === "undefined") return;
    if (!getAccessToken()) return;

    let socket: WebSocket | null = null;
    let disposed = false;
    let attempt = 0;
    let authRenewals = 0;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (disposed) return;
      // Re-read per attempt (#184): the previous socket may have been closed
      // because the credential offered aged out, so a reconnect has to offer
      // whatever is stored *now*. The JWT rides in the Sec-WebSocket-Protocol
      // handshake header, not the URL — query-string credentials leak into
      // access logs (#79).
      const token = getAccessToken();
      if (!token) return; // signed out while disconnected
      const ws = new WebSocket(socketUrl(), [token]);
      socket = ws;

      ws.onopen = () => {
        attempt = 0;
        setConnected(true);
      };

      ws.onmessage = (message: MessageEvent<string>) => {
        // Any frame proves the credential was accepted and the stream is
        // live, so the renewal budget resets (#184) — without this a second
        // token expiry on the same mount would be treated as a hopeless
        // rejection and the feed would stay dark for the rest of the session.
        authRenewals = 0;
        try {
          const parsed = JSON.parse(message.data) as OrgEvent;
          setLastEvent(parsed);
          onEventRef.current?.(parsed);
        } catch {
          // Ignore malformed frames.
        }
      };

      ws.onclose = async (close: CloseEvent) => {
        setConnected(false);
        if (disposed) return;
        if (close.code === AUTH_REJECT_CODE) {
          // #184: 1008 also means "this stream's access token just expired",
          // so renew and reconnect instead of dead-ending the live feed. A
          // rejection that survives renewal (bad org slug, revoked
          // membership) is final, and MAX_AUTH_RENEWALS bounds that case.
          if (authRenewals >= MAX_AUTH_RENEWALS) return;
          authRenewals += 1;
          const renewed = await singleFlightRefresh();
          if (disposed) return;
          // No refresh token stored, or the backend rejected it: stay quiet
          // and let the next HTTP 401 drive the logged-out path — a
          // background socket must not bounce the user out of what they are
          // doing.
          if (!renewed) return;
          attempt = 0;
          connect();
          return;
        }
        const backoff = Math.min(BASE_DELAY_MS * 2 ** attempt, MAX_DELAY_MS);
        const delay = backoff * (0.75 + Math.random() * 0.25); // jitter
        attempt += 1;
        reconnectTimer = setTimeout(connect, delay);
      };
    };

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer !== null) clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [enabled]);

  return { connected, lastEvent };
}