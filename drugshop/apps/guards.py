"""Server-side entitlement and pay-first gate.

Registered after the auth gate in ``create_app()``, so anonymous ``/api/``
requests still get 401 before any entitlement work. The endpoint→app map is
built once, after every blueprint is registered, from the Flask URL map plus
the ownership tables in ``registry.py``.

Two independent checks run here:

* payment first (Phase 2) — only for installs with ``PAYMENT_REQUIRED`` on and
  only for authenticated requests. The pure predicate in
  ``billing.access`` decides whether the active subscription and its paid
  invoices cover access. Login, billing status, the app catalog, page shells,
  and carrier callbacks remain reachable so an unpaid client can see what to
  pay; every operational endpoint is locked.
* entitlements — unchanged. ``None`` means always-on; an app id must be in the
  active entitlement set.

Safety rule: if the entitlement schema is missing (for example a brand-new
deployment that has not run ``init_db()`` yet), the entitlement check fails
open and logs a warning. An empty entitlement table is already fail-open inside
the service. The payment check deliberately fails closed for a
``PAYMENT_REQUIRED`` install with no usable subscription.
"""
import sqlite3

from flask import current_app, g, jsonify, redirect, request, session, url_for

from drugshop.apps import registry
from drugshop.apps.service import entitled_app_ids
from drugshop.billing import access as billing_access
from drugshop.billing import service as billing_service

UNMAPPED = "__unmapped__"


def build_endpoint_map(app):
    """Map every non-static endpoint to an app id, None (always on), or UNMAPPED.

    Explicit endpoint overrides win over blueprint defaults. Unknown
    blueprints are marked UNMAPPED; the coverage test fails CI so a new route
    cannot silently become free.
    """
    mapping = {}
    for rule in app.url_map.iter_rules():
        endpoint = rule.endpoint
        if endpoint == "static":
            continue
        if endpoint in registry.ENDPOINT_APPS:
            mapping[endpoint] = registry.ENDPOINT_APPS[endpoint]
            continue
        blueprint = endpoint.split(".", 1)[0] if "." in endpoint else ""
        if blueprint in registry.ALWAYS_ON_BLUEPRINTS:
            mapping[endpoint] = None
        elif blueprint in registry.BLUEPRINT_APPS:
            mapping[endpoint] = registry.BLUEPRINT_APPS[blueprint]
        else:
            mapping[endpoint] = UNMAPPED
    return mapping


def _request_entitlements():
    """Entitlement ids for this request, cached on ``flask.g``."""
    cached = getattr(g, "entitled_apps", None)
    if cached is not None:
        return cached
    try:
        cached = entitled_app_ids()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        current_app.logger.warning(
            "entitlements unavailable (%s); failing open for this request", exc
        )
        cached = set(registry.APPS)
    g.entitled_apps = cached
    return cached


def _payment_exempt(endpoint):
    """Whether an endpoint stays reachable when the install is unpaid."""
    if endpoint == "static":
        return True
    blueprint = endpoint.split(".", 1)[0] if "." in endpoint else ""
    return blueprint in registry.PAYMENT_EXEMPT_BLUEPRINTS


def _paid_access():
    """Paid-access predicate for this request, cached on ``flask.g``.

    Billing tables are read once. A missing schema or subscription fails
    closed for a ``PAYMENT_REQUIRED`` install instead of handing out access.
    """
    cached = getattr(g, "paid_access", None)
    if cached is not None:
        return cached
    try:
        subscription = billing_service.current_subscription()
        invoice_rows = billing_service.invoices()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        current_app.logger.warning(
            "billing unavailable (%s); payment gate fails closed", exc
        )
        subscription, invoice_rows = None, []
    cached = billing_access.paid_access_satisfied(
        subscription,
        invoice_rows,
        payment_required=True,
    )
    g.paid_access = cached
    return cached


def _payment_payload():
    return {
        "error": "payment required",
        "message": "Your subscription payment is not up to date.",
        "payment_required": True,
    }


def _denial_payload(app_id):
    app = registry.APPS.get(app_id, {})
    return {
        "error": "app not entitled",
        "app": app_id,
        "message": f"{app.get('name', app_id)} is not included in your plan.",
        "upgrade": {"bundle": app.get("bundle") or None},
    }


def register_gate(app):
    """Install the entitlement ``before_request`` hook for this app."""
    endpoint_apps = build_endpoint_map(app)
    app.extensions["endpoint_apps"] = endpoint_apps

    @app.before_request
    def app_gate():
        endpoint = request.endpoint
        if not endpoint:
            return None
        app_id = endpoint_apps.get(endpoint)

        # Pay-first runs before entitlement and before the always-on shortcut,
        # so dashboard, customer, and admin data are locked too. An unpaid
        # client is told what to pay; a paid client still gets the normal
        # plan/upgrade check below.
        if (
            current_app.config.get("PAYMENT_REQUIRED")
            and session.get("uid")
            and not _payment_exempt(endpoint)
            and not _paid_access()
        ):
            current_app.logger.warning(
                "payment required endpoint=%s path=%s", endpoint, request.path
            )
            if request.path.startswith("/api/"):
                return jsonify(_payment_payload()), 403
            return redirect(url_for("web.index", payment="required"))

        if app_id is None:
            return None
        if app_id == UNMAPPED:
            current_app.logger.warning(
                "endpoint %s is not in the app ownership map; allowing", endpoint
            )
            return None

        meta = registry.APPS.get(app_id)
        if meta and meta["always_on"]:
            return None
        if app_id in _request_entitlements():
            return None

        current_app.logger.warning(
            "app access denied endpoint=%s app=%s path=%s",
            endpoint,
            app_id,
            request.path,
        )
        payload = _denial_payload(app_id)
        if request.path.startswith("/api/"):
            return jsonify(payload), 403
        return redirect(url_for("web.index", upgrade=app_id))
