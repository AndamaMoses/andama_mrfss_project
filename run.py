"""Single entry point: python run.py

The Flask app is built by the application factory in ``drugshop/``; ``app`` is
exposed at module level so ``flask --app run`` keeps working. Database
initialization stays explicit (under ``__main__``) as before the cut-over.
"""
from drugshop import create_app
from drugshop.apps.service import ensure_entitlements
from drugshop.auth.service import ensure_admin
from drugshop.db import init_db

app = create_app()

if __name__ == "__main__":
    init_db()
    ensure_admin()
    seeded = ensure_entitlements(
        app.config["DEFAULT_BUNDLE"],
        locked=bool(app.config.get("PAYMENT_REQUIRED")),
    )
    if seeded["seeded"]:
        if seeded.get("locked"):
            print("Entitlements locked: awaiting first verified payment")
        else:
            print(
                f"Entitlements seeded: {seeded['label']} "
                f"({', '.join(seeded['apps'])})"
            )
    print("Drug shop -> http://127.0.0.1:5000  |  Tender Copilot -> http://127.0.0.1:5000/tender")
    app.run(debug=app.config["DEBUG"])
