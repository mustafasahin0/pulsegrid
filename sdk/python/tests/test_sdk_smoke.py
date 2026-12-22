"""Smoke test for the generated pulsegrid_sdk client.

Stubs the urllib3-backed REST layer and asserts the client sends the
X-API-Key header and decodes a typed response. No network access.
"""

import json
from types import SimpleNamespace

import pytest

from pulsegrid_sdk import ApiClient, Configuration, MonitorsApi


class _StubRest:
    """Drop-in for the urllib3 PoolManager behind ``rest.py``.

    ``RESTResponse`` wraps the returned object and reads ``.status``,
    ``.reason``, ``.data`` and ``.headers`` off it.
    """

    def __init__(self, capture):
        self._capture = capture

    def request(self, method, url, **kwargs):
        self._capture["method"] = method
        self._capture["url"] = url
        self._capture["headers"] = kwargs.get("headers") or {}
        body = json.dumps(
            [
                {
                    "id": 7,
                    "org_id": 1,
                    "name": "example",
                    "url": "https://example.com",
                    "method": "GET",
                    "interval_seconds": 60,
                    "timeout_ms": 10000,
                    "expected_status": 200,
                    "keyword": None,
                    "monitor_type": "http",
                    "dns_record_type": "A",
                    "dns_expected_value": None,
                    "grpc_method": None,
                    "grpc_use_tls": None,
                    "udp_payload": None,
                    "udp_expected_response": None,
                    "browser_steps": None,
                    "ssl_expiry_warn_days": 14,
                    "request_headers_json": None,
                    "request_body": None,
                    "json_path_assertion": None,
                    "degraded_threshold_ms": None,
                    "escalation_policy_id": None,
                    "probe_agent_id": None,
                    "regions": ["us-east"],
                    "failure_threshold": 1,
                    "group_id": None,
                    "tags": [],
                    "is_active": True,
                    "last_status": None,
                    "last_latency_ms": None,
                    "last_checked_at": None,
                    "created_at": "2026-01-01T00:00:00Z",
                }
            ]
        )
        return SimpleNamespace(
            status=200,
            reason="OK",
            data=body.encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )


@pytest.fixture
def client(monkeypatch):
    capture = {}
    config = Configuration(host="http://pulsegrid.test")
    config.api_key = {"APIKeyHeader": "pg_live_testkey"}
    api_client = ApiClient(configuration=config)
    monkeypatch.setattr(api_client.rest_client, "pool_manager", _StubRest(capture))
    return api_client, capture


def test_list_monitors_sends_api_key_header(client):
    api_client, capture = client
    api = MonitorsApi(api_client)
    monitors = api.list_monitors_api_v1_monitors_get()
    assert capture["method"] == "GET"
    assert capture["url"].endswith("/api/v1/monitors")
    assert capture["headers"].get("X-API-Key") == "pg_live_testkey"
    assert len(monitors) == 1
    assert monitors[0].id == 7
    assert monitors[0].name == "example"
    assert monitors[0].regions == ["us-east"]
