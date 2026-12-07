"""Reusable pay-first access predicates.

Phase 1 deliberately separates *commercial readiness* from application
entitlements.  This module is pure: callers supply the subscription and invoice
rows; nothing here reads, writes, or verifies a payment processor.

Access control is wired into the application only in a later phase.  Installs
that are not explicitly ``payment_required`` keep their current access, and
Legacy grandfathered installs remain exempt.
"""
from collections.abc import Iterable, Mapping

PAID_BUNDLES = frozenset(("core", "pro", "growth", "tender"))
PAID_INVOICE_STATUS = "paid"
GRANDFATHERED_BUNDLE = "legacy"
GRANDFATHERED_STATUS = "grandfathered"


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _positive(value) -> bool:
    """Whether a numeric fee is positive; malformed values are not positive."""
    try:
        return float(value or 0) > 0
    except (TypeError, ValueError):
        return False


def _kind(invoice: Mapping, kind: str) -> bool:
    return _text(invoice.get("kind")) == kind


def _paid(invoice: Mapping) -> bool:
    return _text(invoice.get("status")) == PAID_INVOICE_STATUS


def _current_monthly_period(subscription: Mapping, invoice: Mapping) -> bool:
    """Whether a paid monthly invoice covers the subscription's current period."""
    period_start = _text(subscription.get("current_period_start"))
    period_end = _text(subscription.get("current_period_end"))
    if not period_start or not period_end:
        return False
    return (
        _text(invoice.get("period_start")) == period_start
        and _text(invoice.get("period_end")) == period_end
    )


def paid_access_satisfied(
    subscription: Mapping | None,
    invoices: Iterable[Mapping],
    *,
    payment_required: bool,
) -> bool:
    """Return whether commercial pay-first conditions are satisfied.

    ``payment_required`` scopes enforcement.  When false (the current default
    for existing installations), this predicate changes nothing.  When true:

    * grandfathered Legacy installs remain exempt;
    * paid bundles require an active subscription;
    * a positive setup fee requires a paid ``setup`` invoice;
    * a positive monthly fee requires a paid ``monthly`` invoice whose period
      matches ``current_period_start`` / ``current_period_end``.

    Application entitlement checks remain the responsibility of ``apps.service``.
    """
    if not payment_required:
        return True
    if subscription is None:
        return False

    bundle = _text(subscription.get("bundle"))
    status = _text(subscription.get("status"))

    if bundle == GRANDFATHERED_BUNDLE and status == GRANDFATHERED_STATUS:
        return True
    if bundle not in PAID_BUNDLES or status != "active":
        return False

    invoice_rows = list(invoices)
    paid_invoices = [invoice for invoice in invoice_rows if _paid(invoice)]

    if _positive(subscription.get("setup_fee")):
        if not any(_kind(invoice, "setup") for invoice in paid_invoices):
            return False

    if _positive(subscription.get("monthly_fee")):
        monthly = [
            invoice
            for invoice in paid_invoices
            if _kind(invoice, "monthly") and _current_monthly_period(subscription, invoice)
        ]
        if not monthly:
            return False

    return True
