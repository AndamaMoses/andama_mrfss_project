"""Phase 2: server-side pay-first enforcement in the request gate."""
import pytest

from drugshop.apps.guards import _payment_exempt
from drugshop.billing import service as billing

START = "2026-12-07"
END = "2027-01-07"


def _enable_payment(app):
    app.config["PAYMENT_REQUIRED"] = True


def _activate_pro(**overrides):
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


def _pay_setup():
    return _pay(billing.create_setup_invoice())


def _pay_current_monthly(period_start=None, period_end=None):
    subscription = billing.current_subscription()
    return _pay(
        billing.create_monthly_invoice(
            period_start or subscription["current_period_start"],
            period_end or subscription["current_period_end"],
        )
    )


def _pay_both():
    _pay_setup()
    _pay_current_monthly()


def test_payment_gate_is_off_for_existing_installs(app_under_test, admin_client):
    assert not app_under_test.config.get("PAYMENT_REQUIRED")

    assert admin_client.get("/api/products").status_code == 200
    assert admin_client.get("/api/dashboard").status_code == 200
    assert admin_client.get("/api/subscription").status_code == 200


def test_payment_exempt_routes_cover_login_billing_catalog_and_callbacks():
    for endpoint in (
        "auth.api_login",
        "web.index",
        "apps.api_apps",
        "billing.api_subscription",
        "payments_callback.momo_callback",
        "static",
    ):
        assert _payment_exempt(endpoint), endpoint

    for endpoint in (
        "sales.api_sales",
        "inventory.api_products",
        "reporting.api_dashboard",
        "customers.api_customers",
        "admin.api_settings",
        "tender.tender_page",
    ):
        assert not _payment_exempt(endpoint), endpoint


def test_unpaid_install_blocks_operational_apis_but_keeps_billing_open(
    app_under_test, admin_client
):
    _enable_payment(app_under_test)

    for path in ("/api/products", "/api/dashboard", "/api/customers"):
        response = admin_client.get(path)
        assert response.status_code == 403, path
        assert response.get_json() == {
            "error": "payment required",
            "message": "Your subscription payment is not up to date.",
            "payment_required": True,
        }

    assert admin_client.get("/api/apps").status_code == 200
    assert admin_client.get("/api/subscription").status_code == 200
    assert admin_client.get("/api/me").status_code == 200
    assert admin_client.get("/login").status_code == 200
    assert admin_client.get("/").status_code == 200


def test_anonymous_api_is_still_rejected_by_auth_before_payment(
    app_under_test, client
):
    _enable_payment(app_under_test)

    response = client.get("/api/products")
    assert response.status_code == 401
    assert response.get_json() == {"error": "login required"}


def test_grandfathered_legacy_install_remains_exempt(app_under_test, admin_client):
    _enable_payment(app_under_test)
    billing.activate(
        "legacy",
        "Onzima",
        contact_name="Existing shop",
        grandfathered=True,
        actor="Andama",
    )

    assert admin_client.get("/api/products").status_code == 200
    assert admin_client.get("/api/patients").status_code == 200
    assert admin_client.get("/api/dashboard").status_code == 200


def test_active_paid_subscription_without_invoices_is_blocked(
    app_under_test, admin_client
):
    _enable_payment(app_under_test)
    _activate_pro()

    response = admin_client.get("/api/products")
    assert response.status_code == 403
    assert response.get_json()["error"] == "payment required"


def test_setup_paid_but_current_monthly_unpaid_is_blocked(
    app_under_test, admin_client
):
    _enable_payment(app_under_test)
    _activate_pro()
    _pay_setup()

    assert admin_client.get("/api/products").status_code == 403


def test_monthly_paid_but_setup_unpaid_is_blocked(app_under_test, admin_client):
    _enable_payment(app_under_test)
    _activate_pro()
    _pay_current_monthly()

    assert admin_client.get("/api/products").status_code == 403


def test_fully_paid_active_subscription_unlocks_the_app(app_under_test, admin_client):
    _enable_payment(app_under_test)
    _activate_pro()
    _pay_both()

    assert admin_client.get("/api/products").status_code == 200
    assert admin_client.get("/api/patients").status_code == 200
    assert admin_client.get("/api/dashboard").status_code == 200


def test_monthly_invoice_for_a_different_period_does_not_unlock(
    app_under_test, admin_client
):
    _enable_payment(app_under_test)
    _activate_pro()
    _pay_setup()
    _pay_current_monthly("2026-11-07", "2026-12-07")

    assert admin_client.get("/api/products").status_code == 403


def test_partial_payment_does_not_unlock(app_under_test, admin_client):
    _enable_payment(app_under_test)
    _activate_pro()

    setup = billing.create_setup_invoice()
    billing.record_payment(
        setup["invoice_no"],
        setup["amount"] - 1,
        method="cash",
        paid_on=START,
    )
    _pay_current_monthly()

    assert admin_client.get("/api/products").status_code == 403


@pytest.mark.parametrize("status", ("past_due", "expired", "cancelled"))
def test_subscription_status_other_than_active_blocks_paid_invoices(
    app_under_test, admin_client, status
):
    _enable_payment(app_under_test)
    _activate_pro()
    _pay_both()
    billing.set_status(status)

    assert admin_client.get("/api/products").status_code == 403


def test_unpaid_page_request_redirects_to_payment_marker(app_under_test, admin_client):
    _enable_payment(app_under_test)

    response = admin_client.get("/tender")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/?payment=required")


def test_payment_denial_is_logged(app_under_test, admin_client, caplog):
    _enable_payment(app_under_test)

    with caplog.at_level("WARNING", logger="drugshop"):
        assert admin_client.get("/api/products").status_code == 403

    assert any("payment required" in record.getMessage() for record in caplog.records)
