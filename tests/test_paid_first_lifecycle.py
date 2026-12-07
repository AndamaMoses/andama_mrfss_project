"""Phase 4: locked fresh installs and paid-first renewal."""
import pytest

from drugshop.apps import service as apps_service
from drugshop.billing import service as billing
from drugshop.db import execute

START = "2026-12-07"
END = "2027-01-07"
NEXT_END = "2027-02-07"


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


def _pay(invoice):
    return billing.record_payment(
        invoice["invoice_no"],
        invoice["amount"],
        method="cash",
        paid_on=START,
        received_by="Andama",
    )


def _next_period_invoice():
    return billing.create_monthly_invoice(END, NEXT_END)


def test_fresh_paid_install_seeds_locked_entitlements(app_under_test):
    execute("DELETE FROM app_entitlements")

    result = apps_service.ensure_entitlements("legacy", locked=True)

    assert result["seeded"] is True
    assert result["locked"] is True
    assert result["bundle"] == "unpaid"
    assert result["label"] == "Awaiting payment"
    assert result["apps"] == []
    assert apps_service.entitled_app_ids() == set()

    rows = apps_service.entitlement_rows()
    assert rows
    assert {row["status"] for row in rows} == {"revoked"}
    assert {row["bundle"] for row in rows} == {"unpaid"}

    plan = apps_service.current_plan()
    assert plan["apps"] == []
    assert plan["bundle"] == "none"
    assert plan["status"] == "inactive"
    assert apps_service.is_entitled("dashboard") is True
    assert apps_service.is_entitled("pos") is False


def test_locked_seed_does_not_touch_a_configured_install(app_under_test):
    before = apps_service.current_plan()

    result = apps_service.ensure_entitlements("core", locked=True)

    assert result["seeded"] is False
    assert result["locked"] is False
    assert apps_service.current_plan() == before


def test_locked_fresh_install_blocks_operational_routes(
    app_under_test, admin_client
):
    execute("DELETE FROM app_entitlements")
    apps_service.ensure_entitlements("legacy", locked=True)
    app_under_test.config["PAYMENT_REQUIRED"] = True

    response = admin_client.get("/api/products")
    assert response.status_code == 403
    assert response.get_json()["error"] == "payment required"
    assert admin_client.get("/api/dashboard").status_code == 403
    assert admin_client.get("/api/apps").status_code == 200
    assert admin_client.get("/api/subscription").status_code == 200


def test_renewal_without_paid_next_period_invoice_is_refused(app_under_test):
    _activate()

    with pytest.raises(billing.BillingError, match="must be paid before renewal"):
        billing.renew(NEXT_END, require_payment=True)

    subscription = billing.current_subscription()
    assert subscription["current_period_end"] == END
    assert subscription["status"] == "active"


def test_renewal_succeeds_after_next_period_monthly_is_paid(app_under_test):
    _activate()
    _pay(_next_period_invoice())

    result = billing.renew(NEXT_END, require_payment=True)

    assert result["ok"] is True
    subscription = billing.current_subscription()
    assert subscription["status"] == "active"
    assert subscription["current_period_start"] == END
    assert subscription["current_period_end"] == NEXT_END
    assert apps_service.current_plan()["expires_at"] == NEXT_END


def test_partial_next_period_payment_does_not_allow_renewal(app_under_test):
    _activate()
    invoice = _next_period_invoice()
    billing.record_payment(
        invoice["invoice_no"],
        invoice["amount"] - 1,
        method="cash",
        paid_on=START,
    )

    with pytest.raises(billing.BillingError, match="must be paid before renewal"):
        billing.renew(NEXT_END, require_payment=True)


def test_paid_invoice_for_a_different_period_does_not_allow_renewal(app_under_test):
    _activate()
    _pay(billing.create_monthly_invoice("2027-02-07", "2027-03-07"))

    with pytest.raises(billing.BillingError, match="must be paid before renewal"):
        billing.renew(NEXT_END, require_payment=True)


def test_void_next_period_invoice_does_not_allow_renewal(app_under_test):
    _activate()
    invoice = _next_period_invoice()
    billing.void_invoice(invoice["invoice_no"], reason="wrong period")

    with pytest.raises(billing.BillingError, match="must be paid before renewal"):
        billing.renew(NEXT_END, require_payment=True)


def test_renewal_without_pay_first_keeps_existing_behavior(app_under_test):
    _activate()

    result = billing.renew(NEXT_END)

    assert result["ok"] is True
    assert billing.current_subscription()["current_period_end"] == NEXT_END


def test_past_due_subscription_renews_after_payment(app_under_test):
    _activate()
    billing.set_status("past_due")

    with pytest.raises(billing.BillingError, match="must be paid before renewal"):
        billing.renew(NEXT_END, require_payment=True)

    _pay(_next_period_invoice())
    billing.renew(NEXT_END, require_payment=True)

    assert billing.current_subscription()["status"] == "active"
    assert billing.current_subscription()["current_period_end"] == NEXT_END


def test_grandfathered_renewal_is_still_refused(app_under_test):
    billing.activate(
        "legacy",
        "Onzima",
        grandfathered=True,
        actor="Andama",
        require_payment=True,
    )

    with pytest.raises(billing.BillingError, match="grandfathered subscriptions"):
        billing.renew(NEXT_END, require_payment=True)


def test_cancelled_renewal_is_still_refused(app_under_test):
    _activate()
    billing.set_status("cancelled")

    with pytest.raises(billing.BillingError, match="cancelled subscriptions"):
        billing.renew(NEXT_END, require_payment=True)


def test_renewal_cli_in_pay_first_mode_requires_paid_invoice(
    app_under_test, monkeypatch
):
    _activate()
    monkeypatch.setenv("DRUGSHOP_PAYMENT_REQUIRED", "1")
    runner = app_under_test.test_cli_runner()
    args = ["revenue", "renew", "--period-end", NEXT_END, "--actor", "Andama"]

    refused = runner.invoke(args=args)
    assert refused.exit_code != 0
    assert "must be paid before renewal" in refused.output

    _pay(_next_period_invoice())
    renewed = runner.invoke(args=args)

    assert renewed.exit_code == 0, renewed.output
    assert f"Renewed: Pro until {NEXT_END}" in renewed.output
    assert billing.current_subscription()["current_period_end"] == NEXT_END
