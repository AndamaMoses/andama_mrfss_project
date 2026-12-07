"""Phase 6: read-only rollout audit for the paid-first model."""
import json

from drugshop.apps import service as apps_service
from drugshop.billing import audit
from drugshop.billing import service as billing

START = "2026-12-07"
END = "2027-01-07"


def _activate(**overrides):
    kwargs = {
        "bundle": "pro",
        "customer_name": "Paid Pharmacy",
        "contact_name": "Dr. A",
        "contact_phone": "+256700000000",
        "start": START,
        "period_end": END,
        "actor": "Andama",
    }
    kwargs.update(overrides)
    return billing.activate(**kwargs)


def _pending_activation():
    apps_service.set_bundle("core")
    return _activate(require_payment=True)


def _pay(invoice):
    return billing.record_payment(
        invoice["invoice_no"],
        invoice["amount"],
        method="cash",
        paid_on=START,
        received_by="Andama",
    )


def _pay_current_terms():
    subscription = billing.current_subscription()
    _pay(billing.create_setup_invoice())
    _pay(
        billing.create_monthly_invoice(
            subscription["current_period_start"],
            subscription["current_period_end"],
        )
    )


def _unlock():
    _pay_current_terms()
    return _activate(require_payment=True)


def _codes(data):
    return {issue["code"] for issue in data["issues"]}


def test_audit_with_pay_first_off_and_no_subscription_is_clean(app_under_test):
    data = audit.build_audit(False, as_of=START)

    assert data["state"] == "not_required"
    assert data["satisfied"] is True
    assert data["ok"] is True
    assert data["errors"] == []
    assert data["subscription"] is None
    assert data["plan"]["bundle"] == "pro"


def test_audit_reports_a_locked_fresh_install_without_failing(app_under_test):
    data = audit.build_audit(True, as_of=START)

    assert data["state"] == "locked"
    assert data["satisfied"] is False
    assert data["ok"] is True
    assert "no_subscription" in _codes(data)


def test_audit_treats_pending_activation_as_expected(app_under_test):
    _pending_activation()
    billing.create_setup_invoice()
    billing.create_monthly_invoice(START, END)

    data = audit.build_audit(True, as_of=START)

    assert data["state"] == "pending"
    assert data["ok"] is True
    assert "activation_pending" in _codes(data)
    assert "plan_change_pending" in _codes(data)
    assert "entitlement_mismatch" not in _codes(data)
    assert data["errors"] == []


def test_audit_reports_paid_install_as_clean(app_under_test):
    _pending_activation()
    _unlock()

    data = audit.build_audit(True, as_of=START)

    assert data["state"] == "paid"
    assert data["satisfied"] is True
    assert data["ok"] is True
    assert data["errors"] == []
    assert data["balance"] == 0
    assert data["plan"]["bundle"] == "pro"
    assert data["subscription"]["status"] == "active"


def test_audit_flags_an_entitlement_mismatch_as_an_error(app_under_test):
    _activate()
    apps_service.set_bundle("core")

    data = audit.build_audit(False, as_of=START)

    assert data["ok"] is False
    assert "entitlement_mismatch" in data["errors"]


def test_audit_flags_an_expired_period(app_under_test):
    _activate(start="2025-12-07", period_end="2026-01-01")

    data = audit.build_audit(False, as_of=START)

    assert data["ok"] is False
    assert "period_expired" in data["errors"]


def test_audit_blocks_pay_first_on_legacy_entitlements_without_a_row(
    app_under_test,
):
    apps_service.set_bundle("legacy")

    data = audit.build_audit(True, as_of=START)

    assert data["state"] == "locked"
    assert data["legacy_exempt"] is False
    assert data["ok"] is False
    assert "legacy_without_subscription" in data["errors"]


def test_audit_cli_labels_legacy_without_a_billing_row(app_under_test):
    apps_service.set_bundle("legacy")
    runner = app_under_test.test_cli_runner()

    result = runner.invoke(args=["revenue", "audit", "--as-of", START])

    assert result.exit_code == 0, result.output
    assert "Entitled:    Legacy (grandfathered)" in result.output
    assert "[LEGACY]" in result.output
    assert "MISMATCH" not in result.output


def test_audit_marks_grandfathered_legacy_as_exempt(app_under_test):
    billing.activate(
        "legacy",
        "Onzima",
        grandfathered=True,
        actor="Andama",
        require_payment=True,
    )

    data = audit.build_audit(True, as_of=START)

    assert data["state"] == "paid"
    assert data["legacy_exempt"] is True
    assert data["ok"] is True
    assert "legacy_exempt" in _codes(data)


def test_audit_warns_when_invoices_are_paid_but_not_activated(app_under_test):
    _pending_activation()
    _pay_current_terms()

    data = audit.build_audit(True, as_of=START)

    assert data["state"] == "pending"
    assert "payment_received_not_activated" in _codes(data)
    assert data["ok"] is True


def test_audit_cli_text_and_success_exit(app_under_test):
    runner = app_under_test.test_cli_runner()

    result = runner.invoke(args=["revenue", "audit", "--as-of", START])

    assert result.exit_code == 0, result.output
    assert "Pay-first:   OFF" in result.output
    assert "Result:      OK" in result.output
    assert "Next:        No action needed." in result.output


def test_audit_cli_locked_install_does_not_fail(app_under_test, monkeypatch):
    monkeypatch.setenv("DRUGSHOP_PAYMENT_REQUIRED", "1")
    runner = app_under_test.test_cli_runner()

    result = runner.invoke(args=["revenue", "audit", "--as-of", START])

    assert result.exit_code == 0, result.output
    assert "State:       LOCKED" in result.output
    assert "no_subscription" in result.output


def test_audit_cli_strict_fails_on_warnings(app_under_test, monkeypatch):
    monkeypatch.setenv("DRUGSHOP_PAYMENT_REQUIRED", "1")
    runner = app_under_test.test_cli_runner()

    result = runner.invoke(
        args=["revenue", "audit", "--as-of", START, "--strict"]
    )

    assert result.exit_code == 1
    assert "no_subscription" in result.output


def test_audit_cli_fails_on_a_hard_mismatch(app_under_test):
    _activate()
    apps_service.set_bundle("core")
    runner = app_under_test.test_cli_runner()

    result = runner.invoke(args=["revenue", "audit", "--as-of", START])

    assert result.exit_code == 1
    assert "entitlement_mismatch" in result.output
    assert "Result:      ATTENTION" in result.output


def test_audit_cli_json_is_stable(app_under_test, monkeypatch):
    _pending_activation()
    monkeypatch.setenv("DRUGSHOP_PAYMENT_REQUIRED", "1")
    runner = app_under_test.test_cli_runner()

    result = runner.invoke(
        args=["revenue", "audit", "--json", "--as-of", START]
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["as_of"] == START
    assert data["state"] == "pending"
    assert data["payment_required"] is True
    assert set(data) == {
        "as_of",
        "payment_required",
        "state",
        "satisfied",
        "legacy_exempt",
        "subscription",
        "plan",
        "balance",
        "open_invoices",
        "issues",
        "errors",
        "warnings",
        "ok",
    }
