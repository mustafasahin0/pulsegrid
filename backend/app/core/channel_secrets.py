"""Encrypted-at-rest secrets for native alert channels (PagerDuty, Opsgenie).

Legacy alert channels keep their credentials (webhook URLs, Telegram bot
token) in ``AlertChannel.config_json`` and rely on read-side masking. A
PagerDuty routing key or an Opsgenie API key is a bearer credential for
a third-party account and must be *usable* at send time, so hashing is
impossible; instead they are Fernet-encrypted at rest in the separate
``AlertChannel.secrets_json`` column and never returned by any read,
never written to the delivery ledger, audit metadata, or logs.

This mirrors the TOTP (``app/core/totp.py``) and OIDC
(``app/core/oidc.py``) precedent: encryption with
``settings.mfa_fernet_key``. Coupling note: rotating
``MFA_ENCRYPTION_KEY`` makes stored channel secrets undecryptable.
Callers must fail closed — a decrypt failure (``InvalidToken``) means
"channel configuration invalid": skip the send, create no ledger row,
and let the retry sweep dead-letter a previously scheduled delivery,
exactly as an unparseable ``config_json`` behaves today.
"""
import json
from typing import Any

from cryptography.fernet import Fernet

from app.core.config import settings

#: Secret config keys per channel type, in storage order. Types absent
#: from this map have no ``secrets_json`` entry; their config stays
#: entirely in ``config_json`` as before.
SECRET_KEYS_BY_TYPE: dict[str, tuple[str, ...]] = {
    "pagerduty": ("routing_key",),
    "opsgenie": ("api_key",),
    "sms": ("account_sid", "auth_token"),
}


def encrypt_channel_secret(plain: str) -> str:
    return Fernet(settings.mfa_fernet_key).encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_channel_secret(ciphertext: str) -> str:
    """Decrypt a stored secret; raises ``InvalidToken`` on bad key/ciphertext."""
    return Fernet(settings.mfa_fernet_key).decrypt(ciphertext.encode("ascii")).decode(
        "utf-8"
    )


def split_channel_config(
    channel_type: str, config: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    """Partition a validated config into (public, secret-plaintext) dicts.

    Only the declared secret keys for *channel_type* move to the
    secret dict; every other key stays in the public dict. Legacy types
    return ``(config, {})`` unchanged.
    """
    secret_keys = SECRET_KEYS_BY_TYPE.get(channel_type, ())
    secrets = {
        key: config[key] for key in secret_keys if key in config and config[key] is not None
    }
    public = {key: value for key, value in config.items() if key not in secret_keys}
    return public, secrets


def encrypt_secrets(secrets: dict[str, str]) -> str | None:
    """Serialize plaintext secrets as a Fernet ``secrets_json`` string."""
    if not secrets:
        return None
    return json.dumps({key: encrypt_channel_secret(value) for key, value in secrets.items()})


def merge_patch_secrets(
    channel_type: str,
    existing_secrets_json: str | None,
    incoming: dict[str, Any],
) -> tuple[dict[str, Any], str | None]:
    """PATCH-time split: preserve stored secrets for absent keys.

    Returns ``(public_config, secrets_json)`` where public config is
    *incoming* minus secret keys, and ``secrets_json`` keeps the
    ciphertext of any secret key absent from *incoming* while
    re-encrypting any present one. Keys whose stored value is missing
    and absent from *incoming* stay absent (the send-time decrypt
    failure then skips cleanly, as for a hand-edited row).
    """
    secret_keys = SECRET_KEYS_BY_TYPE.get(channel_type, ())
    public = {key: value for key, value in incoming.items() if key not in secret_keys}
    if not secret_keys:
        return public, existing_secrets_json
    stored: dict[str, Any] = {}
    if existing_secrets_json:
        try:
            parsed = json.loads(existing_secrets_json)
        except (TypeError, ValueError):
            parsed = {}
        if isinstance(parsed, dict):
            stored = parsed
    merged: dict[str, str] = {}
    for key in secret_keys:
        if key in incoming and incoming[key] is not None:
            merged[key] = encrypt_channel_secret(str(incoming[key]))
        elif key in stored and isinstance(stored[key], str):
            merged[key] = stored[key]
    return public, json.dumps(merged) if merged else None


def decrypt_stored_secrets(
    channel_type: str, secrets_json: str | None
) -> dict[str, str] | None:
    """Decrypt a channel's stored secrets, or ``None`` when unusable.

    ``None`` covers a missing column, unparseable JSON, a missing
    declared key, a non-string ciphertext, or a decrypt failure — the
    worker treats every one as invalid configuration (skip, no ledger
    row) rather than guessing at a partial credential.
    """
    secret_keys = SECRET_KEYS_BY_TYPE.get(channel_type, ())
    if not secret_keys:
        return {}
    if not secrets_json:
        return None
    try:
        parsed = json.loads(secrets_json)
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    secrets: dict[str, str] = {}
    for key in secret_keys:
        ciphertext = parsed.get(key)
        if not isinstance(ciphertext, str):
            return None
        try:
            secrets[key] = decrypt_channel_secret(ciphertext)
        except Exception:  # noqa: BLE001 — bad key/ciphertext: fail closed
            return None
    return secrets
