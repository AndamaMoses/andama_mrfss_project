"""Phase 5: client-facing pay-first screen, markers, and page gating."""
from drugshop.apps import service as apps_service
from drugshop.billing import service as billing

START = "2026-12-07"
END = "2027-01-07"


def _pending_activation():
    apps_service.set_bundle("core")
    return billing.activate(
        "pro",
        "Paid Pharmacy",
        contact_name="Dr. A",
        contact_phone="+256700000000",
        start=START,
        period_end=END,
        actor="Andama",
        require_payment=True,
    )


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
    return billing.activate(
        "pro",
        "Paid Pharmacy",
        start=START,
        period_end=END,
        actor="Andama",
        require_payment=True,
    )


def test_unpaid_index_serves_payment_screen_not_the_spa(
    app_under_test, admin_client
):
    app_under_test.config["PAYMENT_REQUIRED"] = True

    html = admin_client.get("/").get_data(as_text=True)

    assert 'id="paymentRequired"' in html
    assert 'data-payment-state="locked"' in html
    assert "Payment required" in html
    assert 'src="/static/js/boot.js"' not in html
    assert 'id="saleBtn"' not in html
    assert "/api/products" not in html


def test_pending_screen_shows_plan_fees_invoices_and_support(
    app_under_test, admin_client
):
    _pending_activation()
    setup = billing.create_setup_invoice()
    monthly = billing.create_monthly_invoice(START, END)
    app_under_test.config["PAYMENT_REQUIRED"] = True
    app_under_test.config["SUPPORT_WHATSAPP"] = "+256700000000"

    html = admin_client.get("/").get_data(as_text=True)

    assert 'data-payment-state="pending"' in html
    assert "Awaiting payment" in html
    assert "Your plan is recorded" in html
    assert "Pro" in html
    assert "600,000 UGX" in html
    assert "180,000 UGX" in html
    assert setup["invoice_no"] in html
    assert monthly["invoice_no"] in html
    assert "Payment reference" in html
    assert "https://wa.me/256700000000" in html


def test_active_but_unpaid_subscription_is_locked(app_under_test, admin_client):
    billing.activate(
        "pro",
        "Paid Pharmacy",
        start=START,
        period_end=END,
        actor="Andama",
    )
    app_under_test.config["PAYMENT_REQUIRED"] = True

    html = admin_client.get("/").get_data(as_text=True)

    assert 'data-payment-state="locked"' in html
    assert "The current subscription period is not fully paid" in html
    assert 'src="/static/js/boot.js"' not in html


def test_paid_client_sees_the_normal_workspace(app_under_test, admin_client):
    _pending_activation()
    _unlock()
    app_under_test.config["PAYMENT_REQUIRED"] = True

    html = admin_client.get("/").get_data(as_text=True)

    assert 'id="paymentRequired"' not in html
    assert 'src="/static/js/boot.js"' in html
    assert 'id="saleBtn"' in html


def test_grandfathered_legacy_sees_the_normal_workspace(
    app_under_test, admin_client
):
    billing.activate(
        "legacy",
        "Onzima",
        grandfathered=True,
        actor="Andama",
        require_payment=True,
    )
    app_under_test.config["PAYMENT_REQUIRED"] = True

    html = admin_client.get("/").get_data(as_text=True)

    assert 'id="paymentRequired"' not in html
    assert 'src="/static/js/boot.js"' in html


def test_install_with_pay_first_off_still_gets_the_workspace(
    app_under_test, admin_client
):
    html = admin_client.get("/").get_data(as_text=True)

    assert 'id="paymentRequired"' not in html
    assert 'src="/static/js/boot.js"' in html


def test_unpaid_staff_shell_is_redirected_to_the_payment_screen(
    app_under_test, admin_client
):
    app_under_test.config["PAYMENT_REQUIRED"] = True

    response = admin_client.get("/staff")

    assert response.status_code == 302
    assert "payment=required" in response.headers["Location"]


def test_login_page_warns_a_signed_in_unpaid_client(app_under_test, admin_client):
    _pending_activation()
    app_under_test.config["PAYMENT_REQUIRED"] = True

    html = admin_client.get("/login").get_data(as_text=True)

    assert "Workspace awaiting payment" in html
    assert 'data-payment-state="pending"' in html


def test_subscription_api_marks_not_required(app_under_test, admin_client):
    data = admin_client.get("/api/subscription").get_json()

    assert data["payment"] == {
        "required": False,
        "satisfied": True,
        "state": "not_required",
    }


def test_subscription_api_marks_locked(app_under_test, admin_client):
    app_under_test.config["PAYMENT_REQUIRED"] = True

    data = admin_client.get("/api/subscription").get_json()

    assert data["payment"] == {
        "required": True,
        "satisfied": False,
        "state": "locked",
    }


def test_subscription_api_marks_pending(app_under_test, admin_client):
    _pending_activation()
    app_under_test.config["PAYMENT_REQUIRED"] = True

    data = admin_client.get("/api/subscription").get_json()

    assert data["payment"]["state"] == "pending"
    assert data["payment"]["satisfied"] is False


def test_subscription_api_marks_paid(app_under_test, admin_client):
    _pending_activation()
    _unlock()
    app_under_test.config["PAYMENT_REQUIRED"] = True

    data = admin_client.get("/api/subscription").get_json()

    assert data["payment"] == {
        "required": True,
        "satisfied": True,
        "state": "paid",
    }
