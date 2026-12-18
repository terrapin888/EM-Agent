"""Tests for default SQLite configuration, pragmas, schema creation, and JSON persistence."""

from unittest.mock import patch

from sqlalchemy import inspect, text


def test_default_config_uses_instance_sqlite():
    from config import Config

    assert Config.SQLALCHEMY_DATABASE_URI.startswith("sqlite:///")
    assert Config.SQLALCHEMY_DATABASE_URI.endswith("/instance/mailpilot.db")


def test_file_backed_sqlite_pragmas_tables_and_json_persistence(tmp_path, mock_ai_models, monkeypatch):
    from config import Config

    db_file = tmp_path / "nested_instance" / "mailpilot.db"
    db_uri = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", db_uri, raising=False)
    monkeypatch.setattr(Config, "USER_DATA_DIR", tmp_path / "user_sessions", raising=False)
    monkeypatch.setenv("LLM_DISABLE_AUTO_PROBE", "1")

    with patch("app.AIModels", return_value=mock_ai_models):
        from app import create_app
        from models.db import db
        from models.tables import UserSettings

        flask_app = create_app()
        flask_app.config["TESTING"] = True

        with flask_app.app_context():
            assert db_file.parent.is_dir()
            db.create_all()
            assert db_file.is_file()

            tables = set(inspect(db.engine).get_table_names())
            assert {"user", "mails", "todo", "chatbot", "user_settings"}.issubset(tables)

            journal_mode = db.session.execute(text("PRAGMA journal_mode")).scalar()
            busy_timeout = db.session.execute(text("PRAGMA busy_timeout")).scalar()
            assert str(journal_mode).lower() == "wal"
            assert int(busy_timeout) == 5000

            setting = UserSettings.get_or_create("sqlite-user@example.com", "GENERAL", "READ")
            setting.update_settings({"itemsPerPage": 25})

            # Clear session identity map and re-query from SQLite to confirm JSON update persisted.
            db.session.remove()
            reloaded = UserSettings.query.filter_by(
                user_email="sqlite-user@example.com",
                category="GENERAL",
                subcategory="READ",
            ).first()
            assert reloaded is not None
            assert reloaded.settings_data["itemsPerPage"] == 25

            db.session.remove()
            db.engine.dispose()
