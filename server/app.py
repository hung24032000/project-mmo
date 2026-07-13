import os

from flask import Flask

from server.routes import register_routes
from server.scan_control import load_scan_control, save_scan_control
from server.startup import init_accounts_from_csv, init_database


def _pause_scanning_on_startup():
    """Start with job dispatch paused; scanning begins only when the user
    presses "start all" on the dashboard. Set SCAN_AUTOSTART=true to restore
    the old always-on behavior."""
    if os.getenv("SCAN_AUTOSTART", "false").strip().lower() == "true":
        return
    state = load_scan_control()
    save_scan_control(True, state.get("paused_workers"))


def create_app():
    init_database()
    _pause_scanning_on_startup()
    app = Flask(__name__)
    register_routes(app)
    return app


app = create_app()


if __name__ == "__main__":
    init_accounts_from_csv()
    # The Werkzeug debugger allows remote code execution, so it must stay off
    # unless explicitly enabled for local development.
    debug = os.getenv("SERVER_DEBUG", "false").strip().lower() == "true"
    app.run(host="0.0.0.0", port=5050, debug=debug, use_reloader=False)
