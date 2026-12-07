# Phase 6 automation — decision record

**Decision:** Keep Phase 6 automation **deferred**. Do not build self-service
checkout, automated collection, dunning, automatic suspension, or a multi-tenant
operator console at this stage.

**Recorded:** 2026-12-07  
**Owner:** Founder / operator  
**Plan:** [Revenue strategy implementation plan](revenue-strategy-implementation-plan.md), Phase 6  
**Operating model:** [Paid-first runbook](paid-first-runbook.md) — manual,
operator-verified payments

---

## Context

Phases 0–5 of the revenue plan are implemented and approved. The paid-first
model is deliberately manual:

1. the client pays externally;
2. the operator verifies the bank or mobile-money statement;
3. the operator records the payment against the invoice;
4. paid invoices unlock access.

Phase 6 is optional automation. Building it now would add payment-gateway,
dunning, and self-service risk before the manual process has shown a need.

## Decision

Phase 6 stays deferred until at least one reopening trigger is met.

The manual runbook remains the operating procedure. No automation code is added
as part of this decision.

## Reopening triggers

Revisit Phase 6 only when at least one is true:

1. More than 20 paying installations make per-install reporting too slow.
2. Customers ask to buy or renew without operator contact.
3. Manual invoicing produces recurring errors.
4. A second operator needs a portfolio view.
5. The business has a separate merchant account and a clear mandate to collect
   subscriptions online.

## Approved first steps if a trigger is met

If the decision is reopened, build in this order — lowest risk first:

1. **Renewal reminder drafts.** Generate the message and let the operator send
   it. No automatic sending or suspension.
2. **Operator portfolio/aging view.** Show due, overdue, unpaid, and
   grandfathered installs in one read-only screen.
3. **Dunning email drafts.** Draft the follow-up for operator review; do not
   suspend access automatically.
4. **Self-service checkout/collection.** Only with a merchant account, a clear
   mandate, and evidence that the manual process is failing.

## Explicitly out of scope

Do not build these as part of any near-term phase:

- self-service checkout;
- automated card or mobile-money subscription collection;
- a licence server or hard lockout;
- automatic suspension or dunning without operator review;
- a central multi-tenant operator console;
- accounting-system integration;
- per-user or usage-based billing.

## Review cadence

- Review the triggers quarterly.
- Review immediately when onboarding or renewal becomes painful.
- Record any reopening decision in this file and in the plan’s Phase 6 tracker.

## References

- [Revenue strategy implementation plan](revenue-strategy-implementation-plan.md)
- [Paid-first runbook](paid-first-runbook.md)
- [Monthly close checklist](monthly-close-checklist.md)
- [Renewal reminder checklist](renewal-reminder-checklist.md)
