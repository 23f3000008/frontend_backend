import os

from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import event
from sqlalchemy.engine import Engine

import ai_assistant
import migrations
import notifications
import realtime
from config import Config
from models import db
from routes import BLUEPRINTS


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(dbapi_conn, _):
    if dbapi_conn.__class__.__module__.startswith("sqlite3"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    realtime.init_app(app)  # Socket.IO at /socket.io: live chat messages, ticks and unread counts

    for bp in BLUEPRINTS:
        app.register_blueprint(bp)
    ai_assistant.init_app(app)  # AI guidance assistant: /api/ai/* and the `ai-index` command

    with app.app_context():
        db.create_all()
        migrations.upgrade()  # add columns introduced after the tables were first created

    # Meeting reminder emails: a background checker starts with the first request, so CLI commands,
    # tests and the debug reloader's watcher process never run it.
    if app.config["REMINDERS_ENABLED"] and not app.testing:
        @app.before_request
        def _start_reminders():
            notifications.start_reminder_scheduler(app)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.errorhandler(404)
    def not_found(_):
        return jsonify({"message": "Not found"}), 404

    @app.errorhandler(405)
    def not_allowed(_):
        return jsonify({"message": "Method not allowed"}), 405

    @app.errorhandler(413)
    def too_large(_):
        return jsonify({"message": "The uploaded file is too large"}), 413

    @app.errorhandler(500)
    def server_error(_):
        return jsonify({"message": "Something went wrong on the server"}), 500

    @app.cli.command("seed")
    def seed_command():
        """Insert career goals, skills and the admin account."""
        from seed import seed
        seed()
        print("Seeded career goals, skills and admin account.")

    @app.cli.command("migrate")
    def migrate_command():
        """Add any columns missing from an existing database (safe to re-run)."""
        added = migrations.upgrade()
        print("Added: " + ", ".join(added) if added else "Database schema is up to date.")

    @app.cli.command("send-reminders")
    def send_reminders_command():
        """Email the meeting reminders that are due now (a day / an hour before). Safe to run from cron."""
        n = notifications.send_due_reminders()
        print(f"Sent {n} reminder email(s).")

    @app.cli.command("reset-db")
    def reset_db_command():
        """Drop and recreate all tables, then seed."""
        from seed import seed
        db.drop_all()
        db.create_all()
        seed()
        print("Database reset and seeded.")

    return app


app = create_app()

if __name__ == "__main__":
    # `python app.py` and `flask --app app run` both serve the REST API and the Socket.IO endpoint.
    realtime.socketio.run(app, debug=True, port=5000, allow_unsafe_werkzeug=True)
