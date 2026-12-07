# Paid-first runbook

Manual, operator-verified pay-first access for Onzima Dawa. A new client pays
externally; an operator verifies the payment, records it against the invoice,
and re-runs activation. The app never takes card details and never calls a
checkout or payment gateway for a subscription.

Existing Onzima/pilot installs stay grandfathered and are exempt. Pay-first is
opt-in so an existing deployment is unchanged until the flag is set.

## 1. The flag

| Environment variable | Effect |
|---|---|
| `DRUGSHOP_PAYMENT_REQUIRED` unset / `0` | Existing behaviour. Billing records still work, but access is not payment-gated. |
| `DRUGSHOP_PAYMENT_REQUIRED=1` | Paid-first gate on. Unpaid clients get the payment screen; operational APIs return `403 payment required`. |

`config.py` reads the flag at process start. After changing it, **restart the
app**. On Windows PowerShell:

```powershell
$env:DRUGSHOP_PAYMENT_REQUIRED = "1"
python run.py
```

For a production WSGI process, set the variable in the service environment and
restart that process.

## 2. States

| State | Meaning | What the client sees |
|---|---|---|
| `not_required` | Pay-first is off for this install | Normal workspace |
| `locked` | Payment is required and the subscription is not paid | Payment screen with plan, fees, open invoices |
| `pending` | Commercial terms are recorded but payment is not verified | Payment screen with the pending plan and invoices |
| `paid` | Paid invoices cover the current terms | Normal workspace |

Legacy `grandfathered` subscriptions are treated as `paid` and never require a
pay-first invoice.

## 3. Rollout checklist

Do this once per installation when switching from the current access model.

1. **Back up.** Stop the app, copy the database, and verify
   `PRAGMA integrity_check` returns `ok`. Follow
   [onboarding-runbook.md](onboarding-runbook.md) section 2.
2. **Baseline audit.** With the flag still off:

   ```powershell
   flask --app run revenue audit
   ```

   Resolve hard `error` issues before turning the gate on.
3. **Classify existing clients.** Confirm each install is either:
   - Legacy/grandfathered (`revenue activate legacy ... --grandfathered`), or
   - a paid client whose setup and current-period monthly invoices are paid.

   > **Important for the live Onzima install.** Legacy entitlements on their own
   > do not exempt an install. The gate exempts a `bundle=legacy`,
   > `status=grandfathered` subscription row. If the install has Legacy
   > entitlements but no billing row, run the grandfathered activation **before**
   > setting the flag. The audit reports this as
   > `legacy_without_subscription` and exits non-zero.
4. **Turn on the gate.** Set `DRUGSHOP_PAYMENT_REQUIRED=1` and restart.
5. **Smoke test an unpaid account.**
   - Sign in as a new client.
   - `GET /` shows the payment screen, not the workspace.
   - An operational API such as `GET /api/products` returns
     `403 {"error": "payment required"}`.
   - `/api/subscription` is reachable and reports `"payment": {"state": "locked"}`.
6. **Smoke test a paid/Legacy account.**
   - `GET /` shows the normal workspace.
   - The plan card and operational data load normally.
7. **Audit again with the gate on.**

   ```powershell
   flask --app run revenue audit
   flask --app run revenue audit --json
   ```

   Normal locked clients produce `warning` issues, not `error` issues.
8. **Watch logs.** The gate logs `payment required endpoint=...` for blocked
   API calls and `app access denied` for entitlement misses.

### Rollback

The gate is configuration only; there is no schema change. To roll back:

1. Unset `DRUGSHOP_PAYMENT_REQUIRED` (or set it to `0`).
2. Restart the app.
3. Run `flask --app run revenue audit` to confirm the install reports
   `Pay-first: OFF` and `Result: OK`.

Billing rows, invoices, and payments remain in place.

## 4. Onboarding a new paid client

### 4.1 Record the agreement

```powershell
flask --app run revenue activate pro `
  --customer "Example Pharmacy" `
  --contact-name "Dr. A" `
  --contact "+256700000000" `
  --start 2026-12-07 `
  --period-end 2027-01-07 `
  --actor "Andama"
```

With the flag on, this writes a **pending** subscription and grants **no paid
apps**. The client is locked until payment is verified.

### 4.2 Issue the invoices

```powershell
flask --app run revenue invoice setup --due 2026-12-12 --actor "Andama"
flask --app run revenue invoice monthly `
  --period-start 2026-12-07 `
  --period-end 2027-01-07 `
  --due 2026-12-12 `
  --actor "Andama"
```

Use the exact subscription period for the monthly invoice. A monthly invoice
for a different period does not satisfy the gate.

### 4.3 Give the client the invoice numbers

The payment reference is the invoice number (`INV-YYYYMM-####`). The client
sees open invoices, balances, and support contact on the payment screen. Send
the same information by WhatsApp or email if they cannot sign in.

### 4.4 Record the verified payment

Only record a payment after the bank or mobile-money statement confirms it.

```powershell
flask --app run revenue payment record INV-202612-0001 `
  --amount 600000 `
  --method bank `
  --reference "FT-..." `
  --paid-on 2026-12-08 `
  --received-by "Andama"

flask --app run revenue payment record INV-202612-0002 `
  --amount 180000 `
  --method mtn_momo `
  --reference "..." `
  --paid-on 2026-12-08 `
  --received-by "Andama"
```

Do not double-enter a reference. A payment cannot be deleted; a wrong invoice
is voided and reissued.

### 4.5 Unlock

Re-run activation with the same terms:

```powershell
flask --app run revenue activate pro `
  --customer "Example Pharmacy" `
  --start 2026-12-07 `
  --period-end 2027-01-07 `
  --actor "Andama"
```

Once the paid setup and current-period monthly invoices cover the terms, the
subscription becomes `active` and the paid bundle is granted. The client signs
in again and lands in the normal workspace.

> If setup is paid but the current monthly invoice is not, activation stays
> `pending`. That is expected.

## 5. Renewal

Renewal is a separate step from invoicing.

1. Issue the next period's monthly invoice:

   ```powershell
   flask --app run revenue invoice monthly `
     --period-start 2027-01-07 `
     --period-end 2027-02-07 `
     --due 2027-01-10 `
     --actor "Andama"
   ```

2. Record the verified payment:

   ```powershell
   flask --app run revenue payment record INV-... `
     --amount 180000 `
     --method bank `
     --reference "..." `
     --received-by "Andama"
   ```

3. Renew:

   ```powershell
   flask --app run revenue renew --period-end 2027-02-07 --actor "Andama"
   ```

With pay-first on, `revenue renew` refuses to extend unless a paid monthly
invoice covers exactly `2027-01-07..2027-02-07`. Partial, void, and wrong-period
invoices are refused.

A `past_due` subscription can renew to `active` after the next period is paid.
A `cancelled` or `expired` subscription must be reactivated instead.

## 6. Overdue, cancelled, and expired

```powershell
flask --app run revenue status past_due --notes "January invoice unpaid"
flask --app run revenue status expired --notes "period ended"
flask --app run revenue status cancelled --notes "client stopped trading"
```

- `past_due` keeps the workspace locked under pay-first until current invoices
  are paid.
- `expired` is a terminal access state; renew or reactivate as appropriate.
- `cancelled` cannot be renewed. Start a new activation when the client returns.
- A voided invoice has no balance and cannot be paid.

## 7. Legacy and the existing Onzima install

Legacy is not sold. It is created only for the grandfathered install:

```powershell
flask --app run revenue activate legacy `
  --customer "Onzima" `
  --grandfathered `
  --actor "Andama"
```

Legacy activation is immediate even when pay-first is on. It does not require
invoices, does not appear in MRR, and cannot be renewed. Keep the existing
Onzima database and install exactly as they are.

## 8. The audit command

```powershell
flask --app run revenue audit
flask --app run revenue audit --json
flask --app run revenue audit --strict
flask --app run revenue audit --as-of 2026-12-31
```

The audit is read-only. It checks:

- pay-first flag and current state;
- subscription vs entitlement bundle;
- subscription period end vs entitlement expiry;
- expired or due periods;
- paid setup and current-period monthly coverage;
- pending activation and invoices paid but not yet activated;
- Legacy exemption.

`error` issues mean the records disagree and must be fixed before the install is
trusted. `warning` issues include normal states such as a locked fresh install,
an open invoice, a pending plan change, or a renewal due soon.

Exit codes:

| Command | Exit `0` | Exit `1` |
|---|---|---|
| `revenue audit` | No errors | At least one error |
| `revenue audit --strict` | No errors and no warnings | Any error or warning |

Use `--json` for release checks and monitoring. The payload includes
`state`, `satisfied`, `balance`, `open_invoices`, `issues`, `errors`,
`warnings`, and `ok`.

## 9. Fresh-install behaviour

On a new deployment with pay-first on, the first boot seeds locked entitlements:

```text
Entitlements locked: awaiting first verified payment
```

No paid app is active before payment. The empty-table fail-open rule cannot
hand out the full product, because the locked seed writes `revoked` rows under
the `unpaid` bundle. Dashboard metadata and the app catalogue remain available
so the payment screen can render.

If a deployment is started without running the first-boot initializer, the
audit reports `entitlements_unseeded`. Run `python run.py` once, then restart
the production process.

## 10. Troubleshooting

| Symptom | Check |
|---|---|
| Client sees the payment screen after paying | Was the payment recorded against the correct invoice? Does the monthly invoice match the subscription period exactly? Re-run `revenue activate` with the same terms. |
| `monthly invoice for ... must be paid before renewal` | The next-period monthly invoice is missing, unpaid, partial, void, or for a different period. |
| `plan set` / `plan add` refused | Expected in pay-first mode. Use `revenue activate` so payment is verified first. |
| `403 payment required` on every API | The subscription is pending/locked or the paid invoices do not cover the current period. Run `revenue audit`. |
| Legacy client is locked | Confirm the subscription is `bundle=legacy` and `status=grandfathered`. A plain paid bundle is not exempt. |
| `legacy_without_subscription` | Legacy entitlements are active but no grandfathered billing row exists. Run `revenue activate legacy ... --grandfathered` **before** enabling pay-first. |
| `entitlements_unseeded` | Run `python run.py` once to seed, then restart the app. |
| `entitlement_mismatch` | The subscription and entitlement bundle disagree. Re-run activation or correct the entitlement with the operator CLI. |

## 11. Rules of the road

- Verify money **before** recording a payment.
- Use the invoice number as the payment reference.
- Never edit subscription, invoice, or payment rows directly in SQLite.
- Void a wrong invoice and reissue it; do not delete it.
- Do not grant a paid bundle with `plan set` / `plan add` in pay-first mode.
- Keep Legacy exactly as it was; it is not part of the paid-first rollout.
- Leave `DRUGSHOP_PAYMENT_REQUIRED` off until the rollout checklist passes.
