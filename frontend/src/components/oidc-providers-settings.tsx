"use client";

import { useEffect, useState } from "react";
import { Loader2, Plus, Trash2 } from "lucide-react";

import { api, errorMessage } from "@/lib/api";
import type {
  OidcLinkRead,
  OidcProvider,
  OidcProviderTestResult,
} from "@/lib/types";
import {
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";

interface ProviderFormState {
  displayName: string;
  slug: string;
  issuerUrl: string;
  clientId: string;
  clientSecret: string;
  scopes: string;
}

const EMPTY_FORM: ProviderFormState = {
  displayName: "",
  slug: "",
  issuerUrl: "",
  clientId: "",
  clientSecret: "",
  scopes: "openid email profile",
};

function fmtDate(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

export default function OidcProvidersSettings({
  isWriter,
}: {
  isWriter: boolean;
}) {
  const [providers, setProviders] = useState<OidcProvider[]>([]);
  const [links, setLinks] = useState<OidcLinkRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState<ProviderFormState>(EMPTY_FORM);
  const [editingId, setEditingId] = useState<number | null>(null);
  // One-time secret banner: set only right after create/rotate, cleared on
  // any form change or successful reload.
  const [secretShownOnce, setSecretShownOnce] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<
    Record<number, OidcProviderTestResult>
  >({});
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  async function load() {
    setError(null);
    setBusy(true);
    try {
      const [providerList, myLinks] = await Promise.all([
        isWriter
          ? api.listOidcProviders()
          : Promise.resolve({ items: [], total: 0, limit: 50, offset: 0 }),
        api.listMyOidcLinks(),
      ]);
      setProviders(providerList.items);
      setLinks(myLinks);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
      setBusy(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function updateForm(patch: Partial<ProviderFormState>) {
    setForm((prev) => ({ ...prev, ...patch }));
    setSecretShownOnce(null);
  }

  async function onCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!isWriter) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createOidcProvider({
        slug: form.slug,
        display_name: form.displayName,
        issuer_url: form.issuerUrl,
        client_id: form.clientId,
        client_secret: form.clientSecret,
        scopes: form.scopes,
      });
      setSecretShownOnce(created.client_secret);
      setForm(EMPTY_FORM);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function startEdit(provider: OidcProvider) {
    setEditingId(provider.id);
    setSecretShownOnce(null);
    setForm({
      displayName: provider.display_name,
      slug: provider.slug,
      issuerUrl: provider.issuer_url,
      clientId: provider.client_id,
      clientSecret: "",
      scopes: provider.scopes,
    });
  }

  async function onUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (!isWriter || editingId === null) return;
    setBusy(true);
    setError(null);
    try {
      // An empty secret field keeps the stored secret; a value rotates it.
      await api.updateOidcProvider(editingId, {
        display_name: form.displayName,
        issuer_url: form.issuerUrl,
        client_id: form.clientId,
        scopes: form.scopes,
        client_secret: form.clientSecret || undefined,
      });
      if (form.clientSecret) {
        setSecretShownOnce(form.clientSecret);
      }
      setEditingId(null);
      setForm(EMPTY_FORM);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function onToggleEnabled(provider: OidcProvider) {
    setBusy(true);
    setError(null);
    try {
      await api.updateOidcProvider(provider.id, { enabled: !provider.enabled });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function onTest(provider: OidcProvider) {
    setBusy(true);
    setError(null);
    try {
      const result = await api.testOidcProvider(provider.id);
      setTestResults((prev) => ({ ...prev, [provider.id]: result }));
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(provider: OidcProvider) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteOidcProvider(provider.id);
      setConfirmDeleteId(null);
      setTestResults((prev) => {
        const next = { ...prev };
        delete next[provider.id];
        return next;
      });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function onUnlink(link: OidcLinkRead) {
    setBusy(true);
    setError(null);
    try {
      await api.oidcUnlink(link.provider_id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 text-sm text-zinc-400">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading single sign-on settings…
      </div>
    );
  }

  return (
    <section className="space-y-8">
      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {/* Self-service linked identities (all roles) */}
      <div>
        <h3 className="text-sm font-semibold text-zinc-200">
          Your linked identities
        </h3>
        <p className="mt-1 text-sm text-zinc-500">
          Identities linked to your account for single sign-on. Linking
          always requires a password sign-in first and never happens
          automatically.
        </p>
        {links.length === 0 ? (
          <p className="mt-3 text-sm text-zinc-500">No linked identities yet.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {links.map((link) => (
              <li
                key={link.provider_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm"
              >
                <span>
                  <span className="font-medium text-zinc-200">
                    {link.display_name}
                  </span>{" "}
                  <span className="text-zinc-500">
                    · {link.issuer} · linked {fmtDate(link.linked_at)}
                  </span>
                </span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onUnlink(link)}
                  className="text-sm text-rose-400 hover:text-rose-300"
                >
                  Unlink
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Provider administration (owner/admin only) */}
      {!isWriter ? (
        <p className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-400">
          Managing identity providers requires an owner or admin role.
        </p>
      ) : (
        <>
          <div>
            <h3 className="text-sm font-semibold text-zinc-200">
              Identity providers
            </h3>
            <p className="mt-1 text-sm text-zinc-500">
              Per-organization OpenID Connect providers (authorization-code
              flow with PKCE). Client secrets are stored encrypted and are
              never displayed again after creation or rotation.
            </p>
            {providers.length === 0 ? (
              <p className="mt-3 text-sm text-zinc-500">
                No identity providers configured yet.
              </p>
            ) : (
              <ul className="mt-3 space-y-2">
                {providers.map((provider) => (
                  <li
                    key={provider.id}
                    className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-3 text-sm"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-zinc-200">
                        {provider.display_name}
                      </span>
                      <span className="flex items-center gap-2">
                        <label className="flex items-center gap-1 text-zinc-400">
                          <input
                            type="checkbox"
                            checked={provider.enabled}
                            disabled={busy}
                            onChange={() => void onToggleEnabled(provider)}
                          />
                          Enabled
                        </label>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void onTest(provider)}
                          className="text-emerald-400 hover:text-emerald-300"
                        >
                          Test
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => startEdit(provider)}
                          className="text-zinc-300 hover:text-white"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => setConfirmDeleteId(provider.id)}
                          className="text-rose-400 hover:text-rose-300"
                          aria-label={`Delete ${provider.display_name}`}
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </span>
                    </div>
                    <p className="mt-1 break-all text-zinc-500">
                      {provider.slug} · {provider.issuer_url} · client{" "}
                      {provider.client_id}
                      {provider.has_client_secret ? " · secret stored" : " · no secret"}
                      {provider.discovery_verified_at
                        ? ` · discovery verified ${fmtDate(provider.discovery_verified_at)}`
                        : " · discovery unverified"}
                    </p>
                    {testResults[provider.id] ? (
                      <p className="mt-2 text-zinc-400">
                        {testResults[provider.id].ok
                          ? `Discovery OK — ${testResults[provider.id].issuer ?? "issuer"} (authorization ${testResults[provider.id].authorization_endpoint_present ? "present" : "missing"}, token ${testResults[provider.id].token_endpoint_present ? "present" : "missing"}, JWKS ${testResults[provider.id].jwks_uri_present ? "present" : "missing"})`
                          : `Discovery failed: ${testResults[provider.id].error ?? "unknown error"}`}
                      </p>
                    ) : null}
                    {confirmDeleteId === provider.id ? (
                      <div className="mt-2 flex items-center gap-2">
                        <span className="text-rose-300">
                          Delete this provider? Existing links become unusable.
                        </span>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void onDelete(provider)}
                          className="text-sm font-medium text-rose-400 hover:text-rose-300"
                        >
                          Delete
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => setConfirmDeleteId(null)}
                          className="text-sm text-zinc-400 hover:text-zinc-200"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </div>

          {secretShownOnce ? (
            <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-300">
              Secret shown once — it is stored encrypted and never displayed
              again. Copy it now: <span className="font-mono">{secretShownOnce}</span>
            </p>
          ) : null}

          <form
            onSubmit={editingId !== null ? onUpdate : onCreate}
            className="space-y-4 rounded-lg border border-zinc-800 bg-zinc-900 p-4"
          >
            <h4 className="text-sm font-semibold text-zinc-200">
              {editingId !== null ? "Edit provider" : "Add provider"}
            </h4>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="oidc-display-name" className={labelCls}>
                  Display name
                </label>
                <input
                  id="oidc-display-name"
                  required
                  value={form.displayName}
                  onChange={(e) => updateForm({ displayName: e.target.value })}
                  placeholder="Corporate SSO"
                  className={inputCls}
                />
              </div>
              <div>
                <label htmlFor="oidc-slug" className={labelCls}>
                  Slug
                </label>
                <input
                  id="oidc-slug"
                  required
                  disabled={editingId !== null}
                  value={form.slug}
                  onChange={(e) =>
                    updateForm({ slug: e.target.value.trim().toLowerCase() })
                  }
                  placeholder="corp-sso"
                  className={inputCls}
                />
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="oidc-issuer" className={labelCls}>
                  Issuer URL (HTTPS)
                </label>
                <input
                  id="oidc-issuer"
                  required
                  type="url"
                  value={form.issuerUrl}
                  onChange={(e) => updateForm({ issuerUrl: e.target.value })}
                  placeholder="https://idp.example.com/realms/acme"
                  className={inputCls}
                />
              </div>
              <div>
                <label htmlFor="oidc-client-id" className={labelCls}>
                  Client ID
                </label>
                <input
                  id="oidc-client-id"
                  required
                  value={form.clientId}
                  onChange={(e) => updateForm({ clientId: e.target.value })}
                  className={inputCls}
                />
              </div>
              <div>
                <label htmlFor="oidc-client-secret" className={labelCls}>
                  {editingId !== null ? "Client secret (leave blank to keep)" : "Client secret"}
                </label>
                <input
                  id="oidc-client-secret"
                  type="password"
                  required={editingId === null}
                  autoComplete="new-password"
                  value={form.clientSecret}
                  onChange={(e) => updateForm({ clientSecret: e.target.value })}
                  className={inputCls}
                />
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="oidc-scopes" className={labelCls}>
                  Scopes (space-separated; openid is always added)
                </label>
                <input
                  id="oidc-scopes"
                  value={form.scopes}
                  onChange={(e) => updateForm({ scopes: e.target.value })}
                  className={inputCls}
                />
              </div>
            </div>
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={busy}
                className={`${primaryBtnCls} inline-flex items-center gap-2`}
              >
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : editingId === null ? (
                  <Plus className="h-4 w-4" />
                ) : null}
                {editingId !== null ? "Save changes" : "Add provider"}
              </button>
              {editingId !== null ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setEditingId(null);
                    setForm(EMPTY_FORM);
                  }}
                  className={secondaryBtnCls}
                >
                  Cancel
                </button>
              ) : null}
            </div>
          </form>
        </>
      )}
    </section>
  );
}
