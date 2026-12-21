"use client";

import { useEffect, useState } from "react";
import { KeyRound, Loader2 } from "lucide-react";

import { api, errorMessage } from "@/lib/api";
import type { MfaEnrollment, MfaStatus } from "@/lib/types";
import { inputCls, labelCls, primaryBtnCls, secondaryBtnCls } from "@/components/modal";

type Phase =
  | { kind: "loading" }
  | { kind: "error" }
  | { kind: "disabled" }
  | { kind: "enrolling"; enrollment: MfaEnrollment }
  | { kind: "codes"; backupCodes: string[] }
  | { kind: "enabled"; status: MfaStatus }
  | { kind: "step-up"; action: "disable" | "regenerate" };

function fmtDate(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

function BackupCodeList({ codes }: { codes: string[] }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
      <p className="text-sm font-medium text-amber-300">
        These codes will not be shown again. Save them somewhere safe.
      </p>
      <ul className="mt-3 grid grid-cols-2 gap-1 font-mono text-sm text-zinc-200">
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
    </div>
  );
}

export default function MfaSettings() {
  const [phase, setPhase] = useState<Phase>({ kind: "loading" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState("");
  const [stepUpPassword, setStepUpPassword] = useState("");
  const [stepUpCode, setStepUpCode] = useState("");

  async function loadStatus() {
    setError(null);
    setBusy(true);
    try {
      const status = await api.mfaStatus();
      setPhase(
        status.mfa_enabled
          ? { kind: "enabled", status }
          : { kind: "disabled" },
      );
    } catch (err) {
      setError(errorMessage(err));
      setPhase({ kind: "error" });
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void loadStatus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function onEnroll() {
    setBusy(true);
    setError(null);
    try {
      const enrollment = await api.mfaEnroll();
      setPhase({ kind: "enrolling", enrollment });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function onConfirm(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const confirmed = await api.mfaConfirm(code);
      setCode("");
      setPhase({ kind: "codes", backupCodes: confirmed.backup_codes });
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  async function onStepUp(e: React.FormEvent) {
    e.preventDefault();
    if (phase.kind !== "step-up") return;
    setBusy(true);
    setError(null);
    try {
      if (phase.action === "disable") {
        await api.mfaDisable(stepUpPassword, stepUpCode);
        setStepUpPassword("");
        setStepUpCode("");
        setPhase({ kind: "disabled" });
      } else {
        const regenerated = await api.mfaRegenerateBackupCodes(
          stepUpPassword,
          stepUpCode,
        );
        setStepUpPassword("");
        setStepUpCode("");
        setPhase({ kind: "codes", backupCodes: regenerated.backup_codes });
      }
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  function errorBanner() {
    return error ? (
      <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
        {error}
      </p>
    ) : null;
  }

  if (phase.kind === "loading") {
    return (
      <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
        <p className="text-sm text-zinc-500">Loading MFA status…</p>
      </section>
    );
  }

  if (phase.kind === "error") {
    return (
      <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
        <h2 className="text-sm font-semibold">Two-factor authentication</h2>
        {errorBanner()}
        <button
          type="button"
          onClick={() => void loadStatus()}
          disabled={busy}
          className={`${secondaryBtnCls} mt-4`}
        >
          Retry
        </button>
      </section>
    );
  }

  return (
    <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
      <h2 className="flex items-center gap-2 text-sm font-semibold">
        <KeyRound className="h-4 w-4 text-zinc-500" />
        Two-factor authentication (TOTP)
      </h2>
      <p className="mt-1 text-xs text-zinc-500">
        Add a second factor with an authenticator app. A correct password
        alone will no longer sign you in.
      </p>
      {errorBanner()}

      {phase.kind === "disabled" ? (
        <div className="mt-4">
          <p className="text-sm text-zinc-400">MFA is currently off.</p>
          <button
            type="button"
            onClick={() => void onEnroll()}
            disabled={busy}
            className={`${primaryBtnCls} mt-4`}
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Enable MFA
          </button>
        </div>
      ) : null}

      {phase.kind === "enrolling" ? (
        <form onSubmit={onConfirm} className="mt-4 space-y-4">
          <div>
            <p className="text-sm text-zinc-400">
              Scan this in your authenticator app, or enter the secret
              manually:
            </p>
            <p className="mt-2 break-all font-mono text-sm text-zinc-200">
              {phase.enrollment.otpauth_uri}
            </p>
            <p className="mt-2 font-mono text-sm text-zinc-200">
              {phase.enrollment.secret}
            </p>
            <p className="mt-2 text-xs text-zinc-500">
              This secret is shown once.
            </p>
          </div>
          <div>
            <label htmlFor="mfa-confirm-code" className={labelCls}>
              6-digit code from your app
            </label>
            <input
              id="mfa-confirm-code"
              required
              autoComplete="one-time-code"
              inputMode="numeric"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="123456"
              className={inputCls}
            />
          </div>
          <button type="submit" disabled={busy} className={primaryBtnCls}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Confirm
          </button>
        </form>
      ) : null}

      {phase.kind === "codes" ? (
        <div className="mt-4 space-y-4">
          <BackupCodeList codes={phase.backupCodes} />
          <button
            type="button"
            onClick={() => void loadStatus()}
            disabled={busy}
            className={primaryBtnCls}
          >
            I have saved these codes
          </button>
        </div>
      ) : null}

      {phase.kind === "enabled" ? (
        <div className="mt-4 space-y-4">
          <p className="text-sm text-zinc-400">
            MFA is enabled since {fmtDate(phase.status.confirmed_at)}.
          </p>
          <p className="text-sm text-zinc-400">
            Backup codes remaining: {phase.status.backup_codes_remaining}
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                setError(null);
                setPhase({ kind: "step-up", action: "regenerate" });
              }}
              className={secondaryBtnCls}
            >
              Regenerate backup codes
            </button>
            <button
              type="button"
              onClick={() => {
                setError(null);
                setPhase({ kind: "step-up", action: "disable" });
              }}
              className={secondaryBtnCls}
            >
              Disable MFA
            </button>
          </div>
        </div>
      ) : null}

      {phase.kind === "step-up" ? (
        <form onSubmit={onStepUp} className="mt-4 space-y-4">
          <p className="text-sm text-zinc-400">
            {phase.action === "disable"
              ? "Confirm with your password and a current code to disable MFA."
              : "Confirm with your password and a current code to regenerate backup codes."}
          </p>
          <div>
            <label htmlFor="mfa-step-up-password" className={labelCls}>
              Password
            </label>
            <input
              id="mfa-step-up-password"
              type="password"
              required
              autoComplete="current-password"
              value={stepUpPassword}
              onChange={(e) => setStepUpPassword(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="mfa-step-up-code" className={labelCls}>
              Current code
            </label>
            <input
              id="mfa-step-up-code"
              required
              autoComplete="one-time-code"
              inputMode="numeric"
              maxLength={32}
              value={stepUpCode}
              onChange={(e) => setStepUpCode(e.target.value)}
              placeholder="123456"
              className={inputCls}
            />
          </div>
          <div className="flex gap-2">
            <button type="submit" disabled={busy} className={primaryBtnCls}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {phase.action === "disable" ? "Disable MFA" : "Regenerate"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void loadStatus()}
              className={secondaryBtnCls}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : null}
    </section>
  );
}
