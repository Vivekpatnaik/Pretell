"""Security & regulatory compliance verification tests."""

from fastapi.testclient import TestClient

from app.core.audit import AuditLogger
from app.core.config import get_settings
from app.core.security import rate_limiter, validate_alpaca_base_url
from app.main import app

client = TestClient(app)


def test_security_headers_present_on_responses() -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert res.headers.get("cross-origin-resource-policy") == "same-site"

    trading_res = client.get("/v1/trading/controls")
    assert trading_res.status_code == 200
    assert "no-store" in (trading_res.headers.get("cache-control") or "")


def test_legal_compliance_endpoint_disclosures() -> None:
    res = client.get("/v1/meta/legal")
    assert res.status_code == 200
    body = res.json()
    assert body["sebi_registered"] is False
    assert body["sec_finra_registered"] is False
    assert body["no_guaranteed_returns"] is True
    assert body["paper_simulation_default"] is True
    assert body["official_public_feeds_only"] is True
    assert len(body["disclosures"]) >= 3


def test_user_id_injection_and_traversal_blocked() -> None:
    bad = client.get("/v1/trading/controls", params={"user_id": "../../etc/passwd"})
    assert bad.status_code == 400

    bad2 = client.post(
        "/v1/trading/kill-switch",
        json={"user_id": "admin; DROP TABLE", "active": True, "reason": "test"},
    )
    assert bad2.status_code == 400


def test_ssrf_broker_url_rejected() -> None:
    bad_connect = client.post(
        "/v1/trading/broker/connect",
        json={
            "provider": "alpaca",
            "alpaca_api_key": "test",
            "alpaca_api_secret": "test",
            "alpaca_base_url": "http://169.254.169.254/latest/meta-data",
        },
    )
    assert bad_connect.status_code == 400
    assert "official HTTPS Alpaca" in bad_connect.json()["detail"]

    assert validate_alpaca_base_url("https://paper-api.alpaca.markets/") == "https://paper-api.alpaca.markets"


def test_controls_bounds_cannot_be_disabled() -> None:
    extreme = client.patch(
        "/v1/trading/controls",
        json={"max_position_pct": 9999, "max_order_notional": 99999999999},
    )
    assert extreme.status_code == 422


def test_audit_logger_redacts_secrets() -> None:
    logger = AuditLogger()
    ev = logger.log(
        user_id="u1",
        event_type="TEST_REDACT",
        entity_type="security",
        payload={
            "provider": "dhan",
            "dhan_access_token": "super-secret-jwt-value",
            "api_secret": "abc123secret",
            "nested": {"authorization": "Bearer topsecret123456789"},
        },
    )
    assert ev.payload["provider"] == "dhan"
    assert ev.payload["dhan_access_token"] == "***REDACTED***"
    assert ev.payload["api_secret"] == "***REDACTED***"
    assert ev.payload["nested"]["authorization"] == "***REDACTED***"


def test_operator_api_key_enforced_when_configured(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "engine_api_key", "test-strong-key-987")

    unauth = client.post(
        "/v1/trading/kill-switch",
        json={"active": False, "reason": "unauth-attempt"},
    )
    assert unauth.status_code == 401

    auth_ok = client.post(
        "/v1/trading/kill-switch",
        headers={"X-Pretell-Key": "test-strong-key-987"},
        json={"active": False, "reason": "verified"},
    )
    assert auth_ok.status_code == 200


def test_rate_limiter_blocks_burst_flood() -> None:
    rate_limiter.reset()
    for _ in range(5):
        allowed, _ = rate_limiter.check("test-attacker-ip", max_requests=5, window_seconds=60.0)
        assert allowed is True
    blocked, retry_after = rate_limiter.check("test-attacker-ip", max_requests=5, window_seconds=60.0)
    assert blocked is False
    assert retry_after >= 1
    rate_limiter.reset()
