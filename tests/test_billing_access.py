"""Phase 1: pure paid-first access predicate; no app wiring."""
from copy import deepcopy

import pytest

from drugshop.billing.access import PAID_BUNDLES, paid_access_satisfied

PERIOD_START = "2026-12-07"
PERIOD_END = "2027-01-07"

SUBSCRIPTION = {
    "bundle": "pro",
    "status": "active",
    "setup_fee": 600_000,
    "monthly_fee": 180_000,
    "current_period_start": PERIOD_START,
    "current_period_end": PERIOD_END,
}

SETUP_PAID = {
    "kind": "setup",
    "status": "paid",
    "amount": 600_000,
}

MONTHLY_PAID = {
    "kind": "monthly",
    "status": "paid",
    "amount": 180_000,
    "period_start": PERIOD_START,
    "period_end": PERIOD_END,
}


def test_payment_required_false_preserves_existing_access():
    assert paid_access_satisfied(None, [], payment_required=False) is True
    assert paid_access_satisfied(
        {"bundle": "core", "status": "pending"},
        [],
        payment_required=False,
    ) is True


def test_grandfathered_legacy_remains_exempt_when_payment_required():
    legacy = {
        "bundle": "legacy",
        "status": "grandfathered",
        "setup_fee": 0,
        "monthly_fee": 0,
    }
    assert paid_access_satisfied(legacy, [], payment_required=True) is True


def test_legacy_must_actually_be_grandfathered():
    assert paid_access_satisfied(
        {"bundle": "legacy", "status": "active"},
        [SETUP_PAID, MONTHLY_PAID],
        payment_required=True,
    ) is False
    assert paid_access_satisfied(
        {"bundle": "pro", "status": "grandfathered"},
        [SETUP_PAID, MONTHLY_PAID],
        payment_required=True,
    ) is False


def test_missing_subscription_fails_closed_when_payment_required():
    assert paid_access_satisfied(None, [SETUP_PAID, MONTHLY_PAID], payment_required=True) is False


@pytest.mark.parametrize("bundle", sorted(PAID_BUNDLES))
def test_each_paid_bundle_with_setup_and_current_monthly_paid_passes(bundle):
    subscription = {**SUBSCRIPTION, "bundle": bundle}
    invoices = [SETUP_PAID, MONTHLY_PAID]
    assert paid_access_satisfied(subscription, invoices, payment_required=True) is True


@pytest.mark.parametrize(
    "status",
    ("pending", "past_due", "cancelled", "expired", "grandfathered", "unknown", ""),
)
def test_paid_bundle_requires_active_subscription(status):
    subscription = {**SUBSCRIPTION, "status": status}
    invoices = [SETUP_PAID, MONTHLY_PAID]
    assert paid_access_satisfied(subscription, invoices, payment_required=True) is False


@pytest.mark.parametrize("bundle", ("legacy", "none", "custom", "", "CORE", "pro-plus"))
def test_unknown_or_unpaid_bundle_fails(bundle):
    subscription = {**SUBSCRIPTION, "bundle": bundle}
    invoices = [SETUP_PAID, MONTHLY_PAID]
    assert paid_access_satisfied(subscription, invoices, payment_required=True) is False


def test_positive_setup_fee_requires_paid_setup_invoice():
    assert paid_access_satisfied(
        SUBSCRIPTION,
        [MONTHLY_PAID],
        payment_required=True,
    ) is False
    assert paid_access_satisfied(
        SUBSCRIPTION,
        [{**SETUP_PAID, "kind": "monthly"}, MONTHLY_PAID],
        payment_required=True,
    ) is False


def test_positive_monthly_fee_requires_paid_monthly_invoice():
    assert paid_access_satisfied(
        SUBSCRIPTION,
        [SETUP_PAID],
        payment_required=True,
    ) is False
    assert paid_access_satisfied(
        SUBSCRIPTION,
        [SETUP_PAID, {**MONTHLY_PAID, "kind": "setup"}],
        payment_required=True,
    ) is False


@pytest.mark.parametrize(
    "invoice_status",
    ("draft", "unpaid", "partial", "void", "paid ".strip() + "_x", "", None),
)
def test_invoice_must_be_fully_paid(invoice_status):
    invoices = [
        {**SETUP_PAID, "status": invoice_status},
        {**MONTHLY_PAID, "status": invoice_status},
    ]
    assert paid_access_satisfied(SUBSCRIPTION, invoices, payment_required=True) is False


def test_setup_paid_alone_does_not_satisfy_monthly_requirement():
    assert paid_access_satisfied(SUBSCRIPTION, [SETUP_PAID], payment_required=True) is False


def test_monthly_paid_alone_does_not_satisfy_setup_requirement():
    assert paid_access_satisfied(SUBSCRIPTION, [MONTHLY_PAID], payment_required=True) is False


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("period_start", "2026-12-06"),
        ("period_start", "2026-12-08"),
        ("period_start", ""),
        ("period_start", None),
        ("period_end", "2027-01-06"),
        ("period_end", "2027-01-08"),
        ("period_end", ""),
        ("period_end", None),
    ),
)
def test_monthly_invoice_period_must_match_current_period(field, value):
    monthly = {**MONTHLY_PAID, field: value}
    assert paid_access_satisfied(
        SUBSCRIPTION,
        [SETUP_PAID, monthly],
        payment_required=True,
    ) is False


def test_subscription_current_period_must_be_present_for_monthly_requirement():
    for field in ("current_period_start", "current_period_end"):
        subscription = {**SUBSCRIPTION, field: ""}
        assert paid_access_satisfied(
            subscription,
            [SETUP_PAID, MONTHLY_PAID],
            payment_required=True,
        ) is False


def test_positive_fee_checks_are_skipped_only_when_fee_is_not_positive():
    subscription = {**SUBSCRIPTION, "setup_fee": 0, "monthly_fee": 0}
    assert paid_access_satisfied(subscription, [], payment_required=True) is True

    subscription = {**SUBSCRIPTION, "setup_fee": 0}
    assert paid_access_satisfied(subscription, [MONTHLY_PAID], payment_required=True) is True

    subscription = {**SUBSCRIPTION, "monthly_fee": 0}
    assert paid_access_satisfied(subscription, [SETUP_PAID], payment_required=True) is True


def test_extra_unpaid_or_other_period_invoices_do_not_hide_matching_paid_invoice():
    invoices = [
        {**SETUP_PAID, "status": "void"},
        SETUP_PAID,
        {**MONTHLY_PAID, "period_start": "2026-11-07", "period_end": "2026-12-07"},
        {**MONTHLY_PAID, "status": "unpaid"},
        MONTHLY_PAID,
    ]
    assert paid_access_satisfied(SUBSCRIPTION, invoices, payment_required=True) is True


def test_inputs_are_not_mutated_and_one_shot_invoice_iterables_are_supported():
    subscription = deepcopy(SUBSCRIPTION)
    invoices = [deepcopy(SETUP_PAID), deepcopy(MONTHLY_PAID)]
    subscription_snapshot = deepcopy(subscription)
    invoices_snapshot = deepcopy(invoices)

    invoice_iter = iter(invoices)
    assert paid_access_satisfied(subscription, invoice_iter, payment_required=True) is True
    assert subscription == subscription_snapshot
    assert invoices == invoices_snapshot
