"""Page routes: index, login, staff."""
from flask import Blueprint, current_app, redirect, render_template, url_for

from drugshop.apps import registry
from drugshop.apps.service import entitled_app_ids_or_all
from drugshop.auth.guards import current_user
from drugshop.billing import screen

bp = Blueprint("web", __name__)


def _tender_only_install():
    """True when the only sellable app active is Tender Copilot."""
    active = entitled_app_ids_or_all()
    return "tender" in active and not (active & set(registry.PHARMACY_APP_IDS))


def _payment_screen_state():
    """Pay-first state when enforcement is on, otherwise ``None``.

    ``web`` is payment-exempt so the shell can render, which means these page
    routes must apply the same predicate the API gate uses before serving
    operational shells.
    """
    if not current_app.config.get("PAYMENT_REQUIRED"):
        return None
    return screen.payment_marker(required=True)["state"]


@bp.route("/")
def index():
    # Do not hand the pharmacy SPA shell to anonymous visitors; boot.js would
    # only bounce them after the shell flashed. Signed-in users still get the
    # normal workspace, unless pay-first mode says the workspace is locked.
    if not current_user():
        return redirect(url_for("web.login_page"))
    state = _payment_screen_state()
    if state not in (None, screen.STATE_PAID):
        return render_template(
            "payment_required.html",
            **screen.screen_context(
                required=True,
                support_whatsapp=current_app.config.get("SUPPORT_WHATSAPP") or "",
            ),
        )
    return render_template(
        "index.html",
        demo_mode=bool(current_app.config.get("DEMO_MODE")),
    )


@bp.route("/login")
def login_page():
    # The login form is shared auth. Tender-only installs get the Tender
    # Copilot brand and default post-login destination instead of pharmacy copy.
    # A signed-in unpaid client gets a small notice so the lock is visible
    # before they open the workspace.
    state = _payment_screen_state() if current_user() else None
    return render_template(
        "login.html",
        tender_only=_tender_only_install(),
        payment_state=state or "",
    )


@bp.route("/staff")
def staff_page():
    if not current_user():
        return redirect(url_for("web.login_page"))
    if _payment_screen_state() not in (None, screen.STATE_PAID):
        return redirect(url_for("web.index", payment="required"))
    # The staff view is a separate template (not the SPA), so it needs the
    # plan flags at render time instead of the client-side app catalog.
    active = entitled_app_ids_or_all()
    return render_template(
        "staff.html",
        show_patients="patients" in active,
        show_finance="finance" in active,
    )
