# Documentation

Start with the [project README](../README.md) for the product overview and local
setup. The documents below cover operations, packaging, and business context.

## Operations

| Document | Audience | Purpose |
|---|---|---|
| [Render deployment](deployment-render.md) | Owner / demo | Free public demo, environment variables, persistent disk |
| [Onboarding runbook](onboarding-runbook.md) | Installer / support | Backup, first boot, plan activation, smoke checks, handover |
| [Paid-first runbook](paid-first-runbook.md) | Operator / support | Manual verified pay-first onboarding, renewal, rollout checklist, audit, and rollback |
| [Rollback runbook](rollback-runbook.md) | Installer / support | Access, code, and database rollback, plus restore rehearsal |
| [Pilot runbook](pilot-runbook.md) | Operator | Onzima Legacy deployment and the two-week Phase 6 observation |
| [Pilot tracker](pilot-tracker.md) | Operator | Baseline, daily metrics, tickets, and exit decision |
| [Tender standalone](tender-standalone.md) | Installer / sales | Separate-domain mapping, shared sign-in, demo hygiene |

## Product and planning

| Document | Purpose |
|---|---|
| [Mobile money implementation](momo-implementation.md) | Setup, payment lifecycle, API reference, sale guards, and troubleshooting for MTN MoMo and Airtel Money Collections |
| [Implementation status](implementation-status.md) | Consolidated status, evidence, open gaps, and next actions across workstreams |
| [Packaging plan](packaging-plan.md) | Entitlements, launcher, gating, and the phased delivery record |
| [User personas & testing](user-personas-testing.md) | Agent-executable persona journeys, PMF proxies, RBAC matrix, and QA scenarios |
| [Business context](business-context.md) | Customer research behind Onzima Dawa and Tender Copilot |
| [Strategy playbook](strategy-playbook.md) | Commercial rollout notes for the Kampala–Jinja corridor |
| [Revenue strategy](revenue-strategy.md) | Bundles, draft pricing, unit economics, sales motion, and open commercial decisions |
| [Revenue implementation plan](revenue-strategy-implementation-plan.md) | Phased pricing, subscription, invoicing, renewal, UI, and rollout plan with review/test gates |
| [Phase 6 automation decision](phase-6-automation-decision.md) | Decision record: keep Phase 6 automation deferred, with reopening triggers and approved first steps |
| [Modularization plan (Archived)](../archive/modularization/IMPLEMENTATION_PLAN.md) | Internal record of the monolith-to-modules cut-over (Completed) |

## Brand and screenshots

| Asset | Use |
|---|---|
| [Design system](design-system.md) | Dawa Ledger v1.0 — identity, tokens, components, patterns, adoption |
| [UI kit specimen](design/ui-kit.html) | Reviewable HTML kit; open directly in a browser |
| [Banner](assets/banner.svg) | README and presentation header |
| [Favicon](../drugshop/static/img/favicon.svg) | Browser tab, home-screen icon |
| [Web manifest](../drugshop/static/site.webmanifest) | Installable web app metadata |
| [Dashboard](screenshots/dashboard.jpg) | Product tour — operations dashboard |
| [Sign-in](screenshots/login.jpg) | Product tour — staff sign-in |
| [Plan gate](screenshots/plan-gate.jpg) | Product tour — entitlement upgrade prompt |
| [Mobile shift](screenshots/staff-mobile.jpg) | Product tour — phone view |

Product screenshots use the built-in demo seed and synthetic patient names.
