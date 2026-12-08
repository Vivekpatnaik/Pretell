from fastapi.testclient import TestClient

from app.core.audit import AuditLogger
from app.core.config import Settings
from app.domain.models import AssetClass, TradingControls
from app.main import app

client = TestClient(app)


def test_health_defaults_to_safe_paper_mode() -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["default_execution_mode"] == "paper"
    assert body["live_trading_enabled"] is False


def test_safety_status_enforces_invariants() -> None:
    res = client.get("/v1/meta/safety-status")
    assert res.status_code == 200
    body = res.json()
    assert body["paper_trading_default"] is True
    assert body["live_trading_enabled"] is False
    assert body["ai_advisory_only"] is True
    assert body["risk_engine_mandatory"] is True


def test_catalog_covers_all_seven_asset_classes() -> None:
    res = client.get("/v1/instruments/catalog")
    assert res.status_code == 200
    items = res.json()
    classes = {item["asset_class"] for item in items}
    assert classes == {ac.value for ac in AssetClass}


def test_trading_controls_defaults() -> None:
    controls = TradingControls(user_id="user-1")
    assert controls.paper_mode_only is True
    assert controls.live_trading_unlocked is False
    assert controls.kill_switch_active is False


def test_settings_defaults() -> None:
    s = Settings()
    assert s.live_trading_enabled is False
    assert s.default_execution_mode == "paper"


def test_audit_logger_appends_in_reverse_chronological_order() -> None:
    logger = AuditLogger()
    e1 = logger.log(user_id="u1", event_type="ORDER_SUBMITTED", entity_type="order", entity_id="o1")
    e2 = logger.log(user_id="u1", event_type="KILL_SWITCH_TOGGLED", entity_type="controls", severity="critical")
    events = logger.list_for_user("u1")
    assert [e.id for e in events] == [e2.id, e1.id]
