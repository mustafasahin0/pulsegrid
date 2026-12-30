"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { parseIso } from "@/lib/time";
import type {
  CertificateDigest,
  CertificateStatus,
  MeResponse,
  TrackedCertificate,
} from "@/lib/types";
import { CERTIFICATE_STATUSES } from "@/lib/types";

/** Status → badge classes. */
function statusCls(status: CertificateStatus): string {
  switch (status) {
    case "valid":
      return "bg-emerald-500/10 text-emerald-400";
    case "expiring_soon":
      return "bg-amber-500/10 text-amber-400";
    case "expired":
      return "bg-rose-500/10 text-rose-400";
    default:
      return "bg-zinc-800 text-zinc-400";
  }
}

function statusLabel(status: CertificateStatus): string {
  return status
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  try {
    return parseIso(value).toLocaleString();
  } catch {
    return value;
  }
}

/** datetime-local value for a Date, in the browser's local timezone. */
function toLocalInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

/**
 * Human expiry countdown for a certificate row: how many days remain
 * (or how long ago it expired), or "never checked" without a snapshot.
 */
function expiryInfo(cert: TrackedCertificate): {
  label: string;
  cls: string;
} {
  if (!cert.expires_at) {
    return { label: "Never checked", cls: "bg-zinc-800 text-zinc-400" };
  }
  const expires = parseIso(cert.expires_at).getTime();
  const days = Math.round((expires - Date.now()) / 86_400_000);
  if (days < 0) {
    const ago = Math.abs(days);
    return {
      label: `Expired ${ago === 0 ? "today" : `${ago}d ago`}`,
      cls: "bg-rose-500/10 text-rose-400",
    };
  }
  const soon = days <= cert.warn_days_before;
  return {
    label: `Expires in ${days === 0 ? "today" : `${days}d`}`,
    cls: soon
      ? "bg-amber-500/10 text-amber-400"
      : "bg-emerald-500/10 text-emerald-400",
  };
}

interface CertModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  hostname: string;
  port: string;
  warnDays: string;
}

interface CheckModalState {
  id: number;
  hostname: string;
  issuer: string;
  subject: string;
  /** datetime-local value; "" leaves the stored snapshot untouched. */
  expiresAt: string;
}

export default function CertificatesPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [certificates, setCertificates] = useState<TrackedCertificate[]>([]);
  const [expiring, setExpiring] = useState<TrackedCertificate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [statusFilter, setStatusFilter] = useState("");
  const [certModal, setCertModal] = useState<CertModalState | null>(null);
  const [checkModal, setCheckModal] = useState<CheckModalState | null>(null);
  const [digest, setDigest] = useState<CertificateDigest | null>(null);
  // R1: manual certificate writes are deprecated under ai_first_ui —
  // the forms hide behind this flag (fail-open on settings errors).
  const [deprecated, setDeprecated] = useState(false);

  // Only owners/admins may mutate the inventory (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    const list = await api.listCertificates(
      statusFilter ? { status: statusFilter as CertificateStatus } : undefined
    );
    setCertificates(list);
    const soon = await api.listExpiringCertificates();
    setExpiring(soon);
    // The digest is a read-only summary panel; a failure there must not
    // take down the inventory.
    api.certificateDigest().then(setDigest).catch(() => undefined);
  }, [statusFilter]);

  useEffect(() => {
    let cancelled = false;
    api
      .me()
      .then((meResp) => {
        if (!cancelled) setMe(meResp);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled) setDeprecated(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        if (!cancelled) setDeprecated(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Re-fetch (inventory + attention banner) on load and filter changes.
  useEffect(() => {
    if (loading) return;
    let cancelled = false;
    refresh().catch((err) => {
      if (!cancelled) setError(errorMessage(err));
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter]);

  function openCreate() {
    setCertModal({
      mode: "create",
      hostname: "",
      port: "443",
      warnDays: "30",
    });
  }

  function openEdit(cert: TrackedCertificate) {
    setCertModal({
      mode: "edit",
      id: cert.id,
      hostname: cert.hostname,
      port: String(cert.port),
      warnDays: String(cert.warn_days_before),
    });
  }

  /** Create or patch the tracked hostname in the modal, then refresh. */
  async function saveCert(e: React.FormEvent) {
    e.preventDefault();
    if (!certModal) return;
    const hostname = certModal.hostname.trim();
    if (!hostname) {
      setError("Hostname is required.");
      return;
    }
    const port = Number(certModal.port || 443);
    const warnDays = Number(certModal.warnDays || 30);
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      setError("Port must be between 1 and 65535.");
      return;
    }
    if (!Number.isInteger(warnDays) || warnDays < 0 || warnDays > 365) {
      setError("Warn threshold must be between 0 and 365 days.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (certModal.mode === "create") {
        await api.createCertificate({ hostname, port, warn_days_before: warnDays });
      } else if (certModal.id !== undefined) {
        await api.patchCertificate(certModal.id, {
          hostname,
          port,
          warn_days_before: warnDays,
        });
      }
      await refresh();
      setCertModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function openCheck(cert: TrackedCertificate) {
    setCheckModal({
      id: cert.id,
      hostname: cert.hostname,
      issuer: cert.issuer ?? "",
      subject: cert.subject ?? "",
      expiresAt: cert.expires_at
        ? toLocalInput(parseIso(cert.expires_at))
        : "",
    });
  }

  /**
   * POST the observed snapshot. Blank fields are omitted — the backend
   * keeps the stored value and recomputes the status either way.
   */
  async function submitCheck(e: React.FormEvent) {
    e.preventDefault();
    if (!checkModal) return;
    setBusy(true);
    setError(null);
    try {
      await api.recordCertificateCheck(checkModal.id, {
        ...(checkModal.issuer.trim()
          ? { issuer: checkModal.issuer.trim() }
          : {}),
        ...(checkModal.subject.trim()
          ? { subject: checkModal.subject.trim() }
          : {}),
        ...(checkModal.expiresAt
          ? { expires_at: new Date(checkModal.expiresAt).toISOString() }
          : {}),
      });
      await refresh();
      setCheckModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteCert(cert: TrackedCertificate) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteCertificate(cert.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Certificates</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Track TLS expiry per hostname. Record check snapshots and the
            inventory flags anything expired or expiring within its warn
            window.
          </p>
        </div>
        {isWriter && !deprecated && !loading ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            Track hostname
          </button>
        ) : null}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {deprecated ? (
        <p className="rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3 text-sm text-zinc-400">
          Certificate tracking is managed by the AI copilot — ask it to
          track a host.
        </p>
      ) : null}

      {/* Digest summary + untracked https monitor hosts */}
      {digest ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
          <p className="text-sm font-medium text-zinc-200">
            {digest.total} tracked certificate{digest.total === 1 ? "" : "s"}
          </p>
          <div className="mt-2 flex flex-wrap gap-2 text-xs">
            <span className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-emerald-400">
              {digest.valid} valid
            </span>
            <span className="rounded-full bg-amber-500/10 px-2 py-0.5 text-amber-400">
              {digest.expiring_soon} expiring soon
            </span>
            <span className="rounded-full bg-rose-500/10 px-2 py-0.5 text-rose-400">
              {digest.expired} expired
            </span>
            <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-zinc-400">
              {digest.never_checked} never checked
            </span>
          </div>
          {digest.untracked_https_hosts.length > 0 ? (
            <p className="mt-3 text-xs text-zinc-500">
              Not yet tracked:{" "}
              {digest.untracked_https_hosts.map((host) => (
                <span
                  key={`${host.hostname}:${host.port}`}
                  className="mr-2 font-mono text-zinc-400"
                >
                  {host.hostname}:{host.port} ({host.monitor_count}{" "}
                  monitor{host.monitor_count === 1 ? "" : "s"})
                </span>
              ))}
            </p>
          ) : null}
        </div>
      ) : null}

      {/* Attention banner — expired / expiring-soon certificates */}
      {expiring.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-300">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span className="font-medium">
            {expiring.length} certificate{expiring.length === 1 ? "" : "s"} need
            attention:
          </span>
          {expiring.map((cert) => (
            <span
              key={cert.id}
              className="rounded-full bg-zinc-950/50 px-2 py-0.5 font-mono text-xs"
            >
              {cert.hostname}
              {cert.status === "expired" ? " (expired)" : ""}
            </span>
          ))}
        </div>
      ) : null}

      {/* Inventory filter */}
      <div>
        <label className={labelCls} htmlFor="filter-status">
          Status
        </label>
        <select
          id="filter-status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={`${inputCls} sm:max-w-56`}
        >
          <option value="">All statuses</option>
          {CERTIFICATE_STATUSES.map((s) => (
            <option key={s} value={s}>
              {statusLabel(s)}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading certificates…
        </div>
      ) : certificates.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-6 py-16 text-center">
          <ShieldCheck className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm font-medium text-zinc-300">
            No certificates tracked
          </p>
          <p className="mt-1 text-sm text-zinc-500">
            Add the hostnames you care about — record a check and PulseGrid
            keeps the expiry countdown honest.
          </p>
          {isWriter && !deprecated ? (
            <button
              onClick={openCreate}
              className={`${primaryBtnCls} mx-auto mt-4`}
            >
              <Plus className="h-4 w-4" />
              Track hostname
            </button>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          {certificates.map((cert) => {
            const expiry = expiryInfo(cert);
            return (
              <div
                key={cert.id}
                className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <p className="truncate font-mono text-sm font-medium text-zinc-100">
                        {cert.hostname}
                        <span className="text-zinc-500">:{cert.port}</span>
                      </p>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${statusCls(
                          cert.status
                        )}`}
                      >
                        {statusLabel(cert.status)}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${expiry.cls}`}
                      >
                        {expiry.label}
                      </span>
                    </div>
                    <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-zinc-500">
                      {cert.issuer ? (
                        <span className="truncate">
                          CA: <span className="text-zinc-400">{cert.issuer}</span>
                        </span>
                      ) : null}
                      {cert.subject ? (
                        <span className="truncate">
                          Subject:{" "}
                          <span className="text-zinc-400">{cert.subject}</span>
                        </span>
                      ) : null}
                      <span>
                        Warn {cert.warn_days_before}d before expiry
                      </span>
                      <span>
                        Last check: {fmtDateTime(cert.last_checked_at)}
                      </span>
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {isWriter && !deprecated ? (
                      <button
                        onClick={() => openCheck(cert)}
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Record check
                      </button>
                    ) : null}
                    {isWriter && !deprecated ? (
                      <>
                        <button
                          onClick={() => openEdit(cert)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Edit
                        </button>
                        <button
                          onClick={() => void deleteCert(cert)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      </>
                    ) : null}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Create / edit tracked-hostname modal */}
      {certModal && !deprecated ? (
        <Modal
          title={
            certModal.mode === "create"
              ? "Track a hostname"
              : "Edit tracked hostname"
          }
          onClose={() => setCertModal(null)}
        >
          <form onSubmit={saveCert} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="cert-hostname">
                Hostname
              </label>
              <input
                id="cert-hostname"
                type="text"
                required
                maxLength={255}
                value={certModal.hostname}
                onChange={(e) =>
                  setCertModal({ ...certModal, hostname: e.target.value })
                }
                placeholder="api.example.com"
                className={`${inputCls} font-mono`}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="cert-port">
                  Port
                </label>
                <input
                  id="cert-port"
                  type="number"
                  min={1}
                  max={65535}
                  required
                  value={certModal.port}
                  onChange={(e) =>
                    setCertModal({ ...certModal, port: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="cert-warn">
                  Warn days before expiry
                </label>
                <input
                  id="cert-warn"
                  type="number"
                  min={0}
                  max={365}
                  required
                  value={certModal.warnDays}
                  onChange={(e) =>
                    setCertModal({ ...certModal, warnDays: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
            </div>
            <p className="text-[11px] text-zinc-600">
              The issuer, subject and expiry snapshot are captured by
              &ldquo;Record check&rdquo; — the status is computed there, never
              entered by hand.
            </p>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setCertModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {certModal.mode === "create" ? "Track hostname" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* Record-check modal */}
      {checkModal && !deprecated ? (
        <Modal
          title={`Record check — ${checkModal.hostname}`}
          onClose={() => setCheckModal(null)}
        >
          <form onSubmit={submitCheck} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="check-issuer">
                Issuer (optional)
              </label>
              <input
                id="check-issuer"
                type="text"
                maxLength={255}
                value={checkModal.issuer}
                onChange={(e) =>
                  setCheckModal({ ...checkModal, issuer: e.target.value })
                }
                placeholder="Let's Encrypt"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="check-subject">
                Subject (optional)
              </label>
              <input
                id="check-subject"
                type="text"
                maxLength={255}
                value={checkModal.subject}
                onChange={(e) =>
                  setCheckModal({ ...checkModal, subject: e.target.value })
                }
                placeholder="CN=api.example.com"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="check-expires">
                Expires at
              </label>
              <input
                id="check-expires"
                type="datetime-local"
                value={checkModal.expiresAt}
                onChange={(e) =>
                  setCheckModal({ ...checkModal, expiresAt: e.target.value })
                }
                className={inputCls}
              />
              <p className="mt-1 text-[11px] text-zinc-600">
                Leave a field blank to keep the stored value. The status
                (valid / expiring soon / expired) is recomputed from the
                expiry and the warn threshold on submit.
              </p>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setCheckModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Record check
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}