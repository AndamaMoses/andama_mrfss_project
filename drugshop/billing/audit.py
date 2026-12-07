"""Read-only consistency audit for the paid-first rollout.

The audit answers one operator question: *does this installation's commercial
record, entitlement record, and pay-first state agree?* It never writes, never
calls a payment provider, and never changes access.

``errors`` are hard inconsistencies that need attention before the record is
trusted (for example an active subscription whose entitlements point at a
different bundle). Normal states such as "fresh install waiting for its first
client" or "client has an open invoice" are ``warnings`` so a healthy locked
install does not fail a release check.
"""
import sqlite3
from datetime import date

from drugshop.apps import service as apps_service
from drugshop.billing import access, screen, service

RENEWAL_WINDOW_DAYS = 14


def _text(value):
    return "" if value is None else str(value).strip()


def _money(value):
    try:
        amount = float(value or 0)
    except (TypeError, ValueError):
        return 0
    return int(amount) if amount.is_integer() else amount


def _positive(value):
    try:
        return float(value or 0) > 0
    except (TypeError, ValueError):
        return False


def _issue(level, code, message):
    return {"level": level, "code": code, "message": message}


def _paid_invoice(invoices, kind, period_start=None, period_end=None):
    for invoice in invoices:
        if _text(invoice.get("kind")) != kind:
            continue
        if _text(invoice.get("status")) != "paid":
            continue
        if period_start is not None and _text(invoice.get("period_start")) != _text(
            period_start
        ):
            continue
        if period_end is not None and _text(invoice.get("period_end")) != _text(
            period_end
        ):
            continue
        return True
    return False


def _days_until(period_end, today):
    try:
        return (date.fromisoformat(period_end) - date.fromisoformat(today)).days
    except (TypeError, ValueError):
        return None


def _subscription_payload(subscription):
    if subscription is None:
        return None
    keys = (
        "bundle",
        "status",
        "customer_name",
        "contact_name",
        "contact_phone",
        "started_on",
        "current_period_start",
        "current_period_end",
        "setup_fee",
        "monthly_fee",
        "currency",
        "price_book_version",
    )
    return {key: subscription.get(key) for key in keys}


def _entitlement_payload(plan):
    return {
        "bundle": plan.get("bundle"),
        "label": plan.get("label"),
        "status": plan.get("status"),
        "expires_at": plan.get("expires_at"),
        "bootstrap": bool(plan.get("bootstrap")),
        "apps": list(plan.get("apps") or []),
    }


def build_audit(payment_required, *, as_of=None):
    """Return the rollout audit for this installation."""
    today = _text(as_of) or date.today().isoformat()
    try:
        date.fromisoformat(today)
    except ValueError as exc:
        raise ValueError("as_of must be an ISO date (YYYY-MM-DD)") from exc

    try:
        subscription = service.current_subscription()
        invoice_rows = service.invoices()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        return {
            "as_of": today,
            "payment_required": bool(payment_required),
            "state": screen.STATE_LOCKED if payment_required else screen.STATE_NOT_REQUIRED,
            "satisfied": not payment_required,
            "legacy_exempt": False,
            "subscription": None,
            "plan": None,
            "balance": 0,
            "open_invoices": [],
            "issues": [
                _issue(
                    "error",
                    "billing_schema_missing",
                    "billing tables are missing; run `python run.py` once, then retry",
                )
            ],
            "errors": ["billing_schema_missing"],
            "warnings": [],
            "ok": False,
        }

    try:
        plan = apps_service.current_plan()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        plan = {
            "bundle": "unseeded",
            "label": "Unseeded",
            "status": "active",
            "expires_at": None,
            "bootstrap": True,
            "apps": [],
        }

    open_rows = screen.open_invoices(invoice_rows)
    balance = sum(float(row["balance"] or 0) for row in open_rows)
    state = screen.state_for(subscription, invoice_rows, payment_required)
    issues = []
    legacy_exempt = False

    if plan.get("bootstrap"):
        issues.append(_issue(
            "warning",
            "entitlements_unseeded",
            "entitlement table is empty (the app catalogue fails open); "
            "run `python run.py` once to seed the plan",
        ))

    if subscription is None:
        if payment_required:
            if _text(plan.get("bundle")) == "legacy":
                issues.append(_issue(
                    "error",
                    "legacy_without_subscription",
                    "Legacy entitlements are active but no grandfathered "
                    "subscription row exists; enabling pay-first would lock "
                    "this install. Run `revenue activate legacy "
                    "--grandfathered` first.",
                ))
            else:
                issues.append(_issue(
                    "warning",
                    "no_subscription",
                    "no subscription recorded; the workspace stays locked until "
                    "`revenue activate` runs",
                ))
        return _result(
            today, payment_required, state, legacy_exempt, subscription, plan,
            balance, open_rows, issues,
        )

    status = _text(subscription.get("status"))
    bundle = _text(subscription.get("bundle"))
    period_end = _text(subscription.get("current_period_end")) or None
    legacy_exempt = bundle == "legacy" and status == "grandfathered"

    if not plan.get("bootstrap"):
        plan_bundle = _text(plan.get("bundle"))
        plan_expiry = _text(plan.get("expires_at")) or None
        if plan_bundle != bundle:
            level = "warning" if status == "pending" else "error"
            code = "plan_change_pending" if status == "pending" else "entitlement_mismatch"
            message = (
                f"subscription is {bundle} but entitlements are {plan_bundle}"
            )
            if status == "pending":
                message += "; expected until the new terms are paid"
            issues.append(_issue(level, code, message))
        if plan_expiry != period_end:
            level = "warning" if status == "pending" else "error"
            message = (
                f"subscription period ends {period_end or 'never'} but "
                f"entitlements expire {plan_expiry or 'never'}"
            )
            if status == "pending":
                message += "; expected until the new terms are paid"
            issues.append(_issue(level, "expiry_mismatch", message))

    if period_end and status in {"active", "past_due", "grandfathered"}:
        days = _days_until(period_end, today)
        if days is None:
            issues.append(_issue(
                "error",
                "period_malformed",
                f"current period end {period_end!r} is not an ISO date",
            ))
        elif days < 0:
            issues.append(_issue(
                "error",
                "period_expired",
                f"current period ended {period_end}; renew or set the status to expired",
            ))
        elif days <= RENEWAL_WINDOW_DAYS:
            issues.append(_issue(
                "warning",
                "renewal_due",
                f"current period ends {period_end} (in {days} days)",
            ))

    if status == "cancelled":
        issues.append(_issue(
            "warning", "cancelled", "subscription is cancelled; access stays locked"
        ))
    elif status == "expired":
        issues.append(_issue(
            "warning", "expired", "subscription is expired; access stays locked"
        ))
    elif status == "past_due":
        issues.append(_issue(
            "warning",
            "past_due",
            "subscription is past due; settle the open invoices before renewal",
        ))

    if payment_required and not legacy_exempt:
        if state == "paid":
            pass
        elif status == "pending":
            candidate = dict(subscription)
            candidate["status"] = "active"
            covered = access.paid_access_satisfied(
                candidate, invoice_rows, payment_required=True
            )
            if covered:
                issues.append(_issue(
                    "warning",
                    "payment_received_not_activated",
                    "invoices now satisfy the agreed terms; run `revenue activate` "
                    "again to unlock the workspace",
                ))
            else:
                issues.append(_issue(
                    "warning",
                    "activation_pending",
                    "payment is not verified yet; the workspace stays locked",
                ))
        else:
            issues.append(_issue(
                "warning",
                "payment_outstanding",
                "the pay-first gate is locking the workspace; settle the open invoices",
            ))

        if _positive(subscription.get("setup_fee")) and not _paid_invoice(
            invoice_rows, "setup"
        ):
            issues.append(_issue(
                "warning",
                "setup_not_paid",
                "the setup fee has no paid setup invoice",
            ))
        period_start = _text(subscription.get("current_period_start")) or None
        if _positive(subscription.get("monthly_fee")) and not _paid_invoice(
            invoice_rows, "monthly", period_start, period_end
        ):
            issues.append(_issue(
                "warning",
                "monthly_not_paid",
                "the current period has no paid monthly invoice",
            ))

    if legacy_exempt:
        issues.append(_issue(
            "info",
            "legacy_exempt",
            "Legacy grandfathered install; exempt from pay-first enforcement",
        ))

    return _result(
        today, payment_required, state, legacy_exempt, subscription, plan,
        balance, open_rows, issues,
    )


def _result(
    today,
    payment_required,
    state,
    legacy_exempt,
    subscription,
    plan,
    balance,
    open_rows,
    issues,
):
    errors = [issue["code"] for issue in issues if issue["level"] == "error"]
    warnings = [issue["code"] for issue in issues if issue["level"] == "warning"]
    return {
        "as_of": today,
        "payment_required": bool(payment_required),
        "state": state,
        "satisfied": state in screen.PAID_STATES,
        "legacy_exempt": bool(legacy_exempt),
        "subscription": _subscription_payload(subscription),
        "plan": _entitlement_payload(plan),
        "balance": _money(balance),
        "open_invoices": open_rows,
        "issues": issues,
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }
