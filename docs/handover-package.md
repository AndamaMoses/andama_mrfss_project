# Handover package — first paying customer

Companion artifacts to the [onboarding runbook](onboarding-runbook.md) for the first
commercial installation: **Andama Moses** (Communion Engineering Services Ltd, Jinja,
Uganda), Pro bundle, onboarded 2026-11-18 on `instance/customers/andama-moses.db`.

Contents:

1. [One-page customer onboarding sheet](#1-one-page-customer-onboarding-sheet) — the
   commercial record to fill in and hand over.
2. [Handover call script](#2-handover-call-script) — the operator script for the
   handover conversation.

---

## 1. One-page customer onboarding sheet

| Field | Value |
|---|---|
| Customer | Andama Moses — Communion Engineering Services Ltd, Jinja, Uganda |
| Owner / admin user | Andama Moses (`admin`) |
| Contact phone | +256774249927 |
| Support WhatsApp | +256763960055 |
| Installation DB | `instance/customers/andama-moses.db` |
| Uploads | `instance/customers/andama-moses-uploads/` |
| Bundle | Pro |
| Apps granted | `pos`, `inventory`, `patients`, `finance` — `tender` **not** included |
| Lifecycle status | onboarded / active |
| Activation date | 2026-11-18 |
| Subscription period | 2026-11-18 → 2026-12-17 |
| Monthly fee | 180,000 UGX |
| Setup fee | 600,000 UGX — invoiced `INV-202611-0001`, collected via MTN MoMo (no reference captured) |
| Invoice `INV-202611-0001` | setup — amount 600,000, status `paid`, balance 0 |
| Invoice `INV-202611-0002` | monthly — amount 180,000, status `unpaid`, balance 180,000, due 2026-11-25 |
| Invoice `INV-202612-0001` | monthly — amount 180,000, status `unpaid`, balance 180,000, period 2026-12-18 → 2027-01-17, due 2026-12-18 |
| Payments | 1 recorded — 600,000 via `mtn_momo`, received by founder, note: MTN transaction reference not captured |
| Outstanding balance | **360,000 UGX** (180,000 overdue + 180,000 due 2026-12-18) |
| Renewal | pending customer confirmation before **2026-12-17**; next invoice (`INV-202612-0001`) already issued 14 days before expiry |
| Catalog / usage | 0 products, 0 sales, 0 patients at handoff — catalogue ingestion still pending |
| Admin password | bootstrap reset still pending (`flask --app run reset-password admin`) |
| Backup | verified pre-close backup in `instance/backups/` |

Handover checklist:

- [ ] Admin password reset completed on the customer installation.
- [ ] Owner can sign in and sees the entitled apps.
- [ ] Catalogue loaded / stock list imported (POS cannot sell with zero products).
- [ ] Outstanding balance explained and payment plan agreed.
- [ ] Renewal confirmed before 2026-12-17.
- [ ] Support channel confirmed (+256763960055).
- [ ] First 30-day check-in scheduled.

---

## 2. Handover call script

**Purpose:** transition the first paying customer from "activated" to "live and
understood" — access handover, money, renewal, and product readiness — in one
conversation rather than four awkward ones.

**Duration:** ~25 minutes.

### Opening (0–3 min)

1. Confirm identity: "Am I speaking with the owner of Communion Engineering Services?"
2. Confirm the customer is Andama Moses, contact +256774249927.
3. State the purpose: hand over the Pro installation that went live during the pilot,
   confirm money and renewal, and align on what's next.

### State of the installation (3–7 min)

1. The install is live on its own database (`instance/customers/andama-moses.db`) and
   was deployed to Render during the handover phase (see
   [customer-deployment-render.md](customer-deployment-render.md)).
2. Plan: Pro — `pos`, `inventory`, `patients` (Refill Care), `finance`; `tender` is
   not included and shows the upgrade path instead.
3. Expiry: subscription period ends **2026-12-17**; renewal window opened **2026-12-03**.
4. Honest status: zero products, zero sales, zero patients — the shop is live but the
   catalogue is empty. POS cannot take a real sale until stock is loaded.

### Access handover (7–12 min)

1. Reset the admin password (pending `reset-password admin`) and deliver it through a
   private channel; staff default (`grace`) does not exist on this install.
2. Owner logs in, sees entitled apps, `/tender` redirects to the upgrade prompt.
3. Admin Revenue tab is read-only — no write controls are exposed.
4. Confirm the owner knows the support number +256763960055 for issues.

### Money (12–16 min)

1. Outstanding balance: **360,000 UGX**.
2. Breakdown: `INV-202611-0002` — 180,000, period 2026-11-18 → 2026-12-17, overdue
   (due 2026-11-25); `INV-202612-0001` — 180,000, period 2026-12-18 → 2027-01-17, due
   2026-12-18.
3. Setup fee already collected (600,000 via MTN MoMo; no transaction reference was
   captured — recorded as a note, not a fabricated ID).
4. Payment method: MTN MoMo; the operator records payments via
   `revenue payment record <invoice> --amount ... --method ...` when the customer pays.

### Renewal (16–20 min)

1. Confirm the customer wants to continue beyond 2026-12-17.
2. The next-period invoice (`INV-202612-0001`) is already issued and due **2026-12-18**.
3. After payment is recorded: `revenue renew --period-end 2027-01-17` extends the period.
4. Do not set `past_due` or suspend during grace; access stays soft until the founder
   decides.

### Product readiness and close (20–28 min)

1. Catalogue ingestion: load the pharmacy's stock list before real selling.
2. First 30-day check-in and renewal reminder (14 days before expiry) are scheduled.
3. Hand over the one-page sheet and the installation/backup details.
4. Log contact date, answers, and operator in the customer sheet.

### Likely questions

| Question | Honest answer |
|---|---|
| Why is there still a balance owed? | Two monthly invoices, one overdue, one due 2026-12-18; setup already collected. |
| Will access be cut off now? | No — soft expiry; the founder decides on suspension. |
| What is Tender? | Not included in Pro; upgrade path exists. |
| How long until we can sell? | Until the catalogue is loaded. |
| Is our data safe? | SQLite on persistent disk; daily Render snapshots; verified backups in `instance/backups/`. |

### Close

1. Recap: live Pro install, balance due, renewal due 2026-12-17, catalogue pending,
   support +256763960055.
2. Confirm the next concrete step and owner.
