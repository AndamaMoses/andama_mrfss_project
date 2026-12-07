"""Read-only view model for the client-facing pay-first screen.

The request gate in ``drugshop.apps.guards`` enforces payment on API calls.
This module only prepares what a signed-in, unpaid client is allowed to see:
the plan they agreed to, its fees, and the invoices they must settle. It never
grants access, records a payment, or loads operational shop data.

States are deliberately explicit so the page, the API marker, and tests use the
same vocabulary:

``not_required``
    This install does not enforce pay-first; the normal workspace applies.
``locked``
    Payment is required and no paid, current subscription covers access.
``pending``
    Commercial terms are recorded but payment is not verified yet.
``paid``
    The subscription and its current invoices satisfy the pay-first contract.
"""
import sqlite3

from drugshop.apps.registry import bundle_label
from drugshop.billing import access, service
from drugshop.billing.catalog import CURRENCY

STATE_NOT_REQUIRED = "not_required"
STATE_LOCKED = "locked"
STATE_PENDING = "pending"
STATE_PAID = "paid"

OPEN_INVOICE_STATUSES = ("unpaid", "partial")
PAID_STATES = frozenset((STATE_PAID, STATE_NOT_REQUIRED))


def _text(value):
    return "" if value is None else str(value).strip()


def _money(value):
    try:
        amount = float(value or 0)
    except (TypeError, ValueError):
        return 0
    return int(amount) if amount.is_integer() else amount


def read_rows():
    """Read billing rows, tolerating a pre-migration schema.

    The gate fails closed when billing is missing; the screen still renders an
    explanatory page rather than a 500 during an upgrade window.
    """
    try:
        return service.current_subscription(), service.invoices()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        return None, []


def state_for(subscription, invoice_rows, required):
    """Return the pay-first state for already-read billing rows."""
    if not required:
        return STATE_NOT_REQUIRED
    if access.paid_access_satisfied(
        subscription,
        invoice_rows,
        payment_required=True,
    ):
        return STATE_PAID
    if subscription is not None and _text(subscription.get("status")) == "pending":
        return STATE_PENDING
    return STATE_LOCKED


def marker_for(subscription, invoice_rows, required):
    """Small JSON-safe marker shared by the subscription API and tests."""
    state = state_for(subscription, invoice_rows, required)
    return {
        "required": bool(required),
        "satisfied": state in PAID_STATES,
        "state": state,
    }


def payment_marker(required):
    """Marker for callers that have not already read the billing rows."""
    subscription, invoice_rows = read_rows()
    return marker_for(subscription, invoice_rows, required)


def open_invoices(invoice_rows):
    """Invoice rows with money still owed, as shown to the client."""
    invoices = []
    for row in invoice_rows:
        if _text(row.get("status")) not in OPEN_INVOICE_STATUSES:
            continue
        invoices.append({
            "invoice_no": row["invoice_no"],
            "kind": row["kind"],
            "due_date": row["due_date"],
            "period_start": row["period_start"],
            "period_end": row["period_end"],
            "amount": _money(row["amount"]),
            "paid": _money(row["paid"]),
            "balance": _money(row["balance"]),
            "currency": row["currency"] or CURRENCY,
            "status": row["status"],
        })
    return invoices


def _support_link(whatsapp):
    digits = "".join(char for char in _text(whatsapp) if char.isdigit())
    return f"https://wa.me/{digits}" if digits else ""


def screen_context(required, support_whatsapp=""):
    """Everything the payment-required template may display."""
    subscription, invoice_rows = read_rows()
    state = state_for(subscription, invoice_rows, required)
    open_rows = open_invoices(invoice_rows)
    balance = sum(float(invoice["balance"] or 0) for invoice in open_rows)

    if subscription is None:
        plan_label = "Not activated"
        plan_status = "unactivated"
        setup_fee = 0
        monthly_fee = 0
        currency = CURRENCY
        period_start = None
        period_end = None
    else:
        bundle = _text(subscription["bundle"])
        plan_label = bundle_label(bundle)
        plan_status = _text(subscription["status"]) or "unknown"
        setup_fee = _money(subscription["setup_fee"])
        monthly_fee = _money(subscription["monthly_fee"])
        currency = subscription["currency"] or CURRENCY
        period_start = subscription["current_period_start"]
        period_end = subscription["current_period_end"]

    return {
        "payment_state": state,
        "payment_required": bool(required),
        "plan_label": plan_label,
        "plan_status": plan_status,
        "setup_fee": setup_fee,
        "monthly_fee": monthly_fee,
        "currency": currency,
        "balance": _money(balance),
        "open_invoices": open_rows,
        "period_start": period_start,
        "period_end": period_end,
        "support_whatsapp": _text(support_whatsapp),
        "support_link": _support_link(support_whatsapp),
    }
