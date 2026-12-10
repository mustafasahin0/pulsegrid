"""Issue #69: alert-channel credentials must not leak to read-only members.

``GET /alert-channels`` is open to every org member, but a channel
``config`` holds capability credentials: Slack/Discord/Teams incoming
``webhook_url`` values and the Telegram ``bot_token``. A read-only
member (role ``member``) must therefore see those fields redacted,
while owner/admin (the writer roles that create/rotate channels) keep
receiving the full config. Non-secret config (``chat_id``, email
recipients) stays visible to everyone.
"""
from httpx import ASGITransport, AsyncClient

from app.main import app

CHANNELS = "/api/v1/alert-channels"
SLACK_URL = "https://hooks.slack.com/services/T000TEST/SLACKSECRET69"
DISCORD_URL = "https://discord.com/api/webhooks/1234567890/DISCORDSECRET69"
TEAMS_URL = "https://outlook.office.com/webhook/TEAMSSECRET69/IncomingWebhook/abc"
TELEGRAM_TOKEN = "123456789:AAFakeTokenSECRET69"
TELEGRAM_CHAT_ID = "-1001234567890"
SECRETS = (SLACK_URL, DISCORD_URL, TEAMS_URL, TELEGRAM_TOKEN)


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _create_all_channels(auth_client) -> None:
    for channel_type, config in (
        ("slack", {"webhook_url": SLACK_URL}),
        ("discord", {"webhook_url": DISCORD_URL}),
        ("teams", {"webhook_url": TEAMS_URL}),
        ("telegram", {"bot_token": TELEGRAM_TOKEN, "chat_id": TELEGRAM_CHAT_ID}),
        ("email", {"emails": ["oncall@test.io"]}),
    ):
        resp = await auth_client.post(
            CHANNELS, json={"type": channel_type, "config": config}
        )
        assert resp.status_code == 201, resp.text


async def test_member_list_redacts_alert_channel_credentials(auth_client):
    await _create_all_channels(auth_client)
    member = await _make_teammate(auth_client, "reader69@test.io", role="member")

    resp = await member.get(CHANNELS)
    assert resp.status_code == 200, resp.text
    for secret in SECRETS:
        assert secret not in resp.text

    by_type = {c["type"]: c for c in resp.json()}
    assert set(by_type) == {"slack", "discord", "teams", "telegram", "email"}
    for channel_type in ("slack", "discord", "teams"):
        assert by_type[channel_type]["config"]["webhook_url"] == "********"
    # Non-secret Telegram/email config remains visible to members.
    assert by_type["telegram"]["config"]["bot_token"] == "********"
    assert by_type["telegram"]["config"]["chat_id"] == TELEGRAM_CHAT_ID
    assert by_type["email"]["config"]["emails"] == ["oncall@test.io"]


async def test_owner_and_admin_list_see_full_alert_channel_config(auth_client):
    await _create_all_channels(auth_client)

    owner_resp = await auth_client.get(CHANNELS)
    assert owner_resp.status_code == 200, owner_resp.text
    for secret in SECRETS:
        assert secret in owner_resp.text

    admin = await _make_teammate(auth_client, "admin69@test.io", role="admin")
    admin_resp = await admin.get(CHANNELS)
    assert admin_resp.status_code == 200, admin_resp.text
    for secret in SECRETS:
        assert secret in admin_resp.text
