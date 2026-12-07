"""Phase 3: paid-first activation records terms before granting access."""
from drugshop.apps import service as apps_service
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
        "require_payment": True,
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


def _issue_and_pay_both():
    subscription = billing.current_subscription()
    _pay(billing.create_setup_invoice())
    _pay(
        billing.create_monthly_invoice(
            subscription["current_period_start"],
            subscription["current_period_end"],
        )
    )


def _plan():
    return apps_service.current_plan()


def test_pending_activation_grants_no_entitlements(app_under_test):
    apps_service.set_bundle("core")

    result = _activate()

    assert result["note"] == "pending payment"
    assert result["apps"] == []
    subscription = billing.current_subscription()
    assert subscription["status"] == "pending"
    assert subscription["bundle"] == "pro"
    assert _plan()["bundle"] == "core"


def test_pending_subscription_can_be_invoiced(app_under_test):
    _activate()

    setup = billing.create_setup_invoice()
    monthly = billing.create_monthly_invoice(START, END)

    assert setup["kind"] == "setup"
    assert setup["amount"] == 600_000
    assert monthly["kind"] == "monthly"
    assert monthly["period_start"] == START
    assert monthly["period_end"] == END


def test_setup_payment_alone_keeps_activation_pending(app_under_test):
    apps_service.set_bundle("core")
    _activate()
    _pay(billing.create_setup_invoice())

    result = _activate()

    assert result["note"] == "pending payment"
    assert billing.current_subscription()["status"] == "pending"
    assert _plan()["bundle"] == "core"


def test_paid_setup_and_monthly_unlock_the_bundle(app_under_test):
    apps_service.set_bundle("core")
    _activate()
    _issue_and_pay_both()

    result = _activate()

    assert result["note"] == "activated"
    assert billing.current_subscription()["status"] == "active"
    assert _plan()["bundle"] == "pro"
    assert {"pos", "inventory", "patients", "finance"} <= set(_plan()["apps"])


def test_repeating_unlock_is_idempotent(app_under_test):
    apps_service.set_bundle("core")
    _activate()
    _issue_and_pay_both()
    _activate()
    events_before = len(billing.subscription_events(100))

    result = _activate()

    assert result["note"] == "already active"
    assert billing.current_subscription()["status"] == "active"
    assert len(billing.subscription_events(100)) == events_before


def test_grandfathered_legacy_still_activates_immediately(app_under_test):
    result = billing.activate(
        "legacy",
        "Onzima",
        actor="Andama",
        grandfathered=True,
        require_payment=True,
    )

    assert result["note"] == "activated"
    assert billing.current_subscription()["status"] == "grandfathered"
    assert _plan()["bundle"] == "legacy"
    assert {"pos", "inventory", "patients", "finance", "alerts", "tender"} <= set(
        _plan()["apps"]
    )


def test_plan_change_keeps_old_plan_until_new_terms_are_paid(app_under_test):
    billing.activate(
        "core",
        "Paid Pharmacy",
        start=START,
        period_end=END,
        actor="Andama",
    )
    assert _plan()["bundle"] == "core"

    result = _activate()

    assert result["note"] == "pending payment"
    assert billing.current_subscription()["status"] == "pending"
    assert billing.current_subscription()["bundle"] == "pro"
    assert _plan()["bundle"] == "core"

    _issue_and_pay_both()
    result = _activate()

    assert result["note"] == "activated"
    assert billing.current_subscription()["status"] == "active"
    assert _plan()["bundle"] == "pro"


def test_cli_activate_in_pay_first_mode_prints_pending_next_steps(
    app_under_test, monkeypatch
):
    apps_service.set_bundle("core")
    monkeypatch.setenv("DRUGSHOP_PAYMENT_REQUIRED", "1")
    runner = app_under_test.test_cli_runner()

    result = runner.invoke(
        args=[
            "revenue",
            "activate",
            "pro",
            "--customer",
            "Paid Pharmacy",
            "--start",
            START,
            "--period-end",
            END,
            "--actor",
            "Andama",
        ]
    )

    assert result.exit_code == 0, result.output
    assert "Pending payment: Pro" in result.output
    assert "Next: issue the setup and current-period monthly invoices" in result.output
    assert billing.current_subscription()["status"] == "pending"
    assert _plan()["bundle"] == "core"


def test_cli_second_activate_unlocks_after_payments(app_under_test, monkeypatch):
    apps_service.set_bundle("core")
    monkeypatch.setenv("DRUGSHOP_PAYMENT_REQUIRED", "1")
    runner = app_under_test.test_cli_runner()
    args = [
        "revenue",
        "activate",
        "pro",
        "--customer",
        "Paid Pharmacy",
        "--start",
        START,
        "--period-end",
        END,
        "--actor",
        "Andama",
    ]
    assert runner.invoke(args=args).exit_code == 0
    _issue_and_pay_both()

    result = runner.invoke(args=args)

    assert result.exit_code == 0, result.output
    assert "Activated: Pro" in result.output
    assert billing.current_subscription()["status"] == "active"
    assert _plan()["bundle"] == "pro"


def test_plan_set_and_plan_add_are_refused_in_pay_first_mode(
    app_under_test, monkeypatch
):
    apps_service.set_bundle("core")
    monkeypatch.setenv("DRUGSHOP_PAYMENT_REQUIRED", "1")
    runner = app_under_test.test_cli_runner()

    set_result = runner.invoke(args=["plan", "set", "pro"])
    add_result = runner.invoke(args=["plan", "add", "alerts"])

    for result in (set_result, add_result):
        assert result.exit_code != 0
        assert "pay-first mode is on" in result.output
    assert _plan()["bundle"] == "core"
