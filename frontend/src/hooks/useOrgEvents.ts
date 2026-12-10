"use client";

/**
 * useOrgEvents — realtime organization event stream over WebSocket.
 *
 * Connects to /api/ws (nginx proxies the upgrade to FastAPI) and
 * reconnects automatically with exponential backoff + jitter. The access
 * JWT is offered as the WebSocket subprotocol (Sec-WebSocket-Protocol
 * header) instead of a ?token= query parameter so it never lands in
 * proxy/backend access logs (issue #79); the backend echoes it back on
 * accept. Missing/invalid credentials are rejected with close code 1008,
 * which is treated as final (retrying a bad token is futile); any other
 * disconnect reconnects.
 */
import { useEffect, useRef, useState } from "react";

import { getAccessToken, getActiveOrgSlug } from "@/lib/api";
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
/** Close code the backend uses for missing/invalid tokens — not retryable. */
const AUTH_REJECT_CODE = 1008;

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
    const token = getAccessToken();
    if (!token) return;

    let socket: WebSocket | null = null;
    let disposed = false;
    let attempt = 0;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (disposed) return;
      // The JWT rides in the Sec-WebSocket-Protocol handshake header, not
      // the URL — query-string credentials leak into access logs (#79).
      const ws = new WebSocket(socketUrl(), [token]);
      socket = ws;

      ws.onopen = () => {
        attempt = 0;
        setConnected(true);
      };

      ws.onmessage = (message: MessageEvent<string>) => {
        try {
          const parsed = JSON.parse(message.data) as OrgEvent;
          setLastEvent(parsed);
          onEventRef.current?.(parsed);
        } catch {
          // Ignore malformed frames.
        }
      };

      ws.onclose = (close: CloseEvent) => {
        setConnected(false);
        if (disposed) return;
        if (close.code === AUTH_REJECT_CODE) return; // bad token: stop retrying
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