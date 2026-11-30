from sqlalchemy import create_engine, inspect, text
from services.database import DatabaseService


def test_old_database_migrates_idempotently_and_is_backed_up(tmp_path):
    path = tmp_path / "old.db"
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE tasks (id INTEGER PRIMARY KEY, title VARCHAR(255) NOT NULL)"))
        connection.execute(text("INSERT INTO tasks (title) VALUES ('Conserver')"))
    db = DatabaseService(engine)
    try:
        db.create_tables()
        db.create_tables()
        assert {"sync_id", "sync_snapshot", "duration", "project_id"} <= {column["name"] for column in inspect(engine).get_columns("tasks")}
        with engine.connect() as connection:
            assert connection.execute(text("SELECT title FROM tasks")).scalar() == "Conserver"
            assert connection.execute(text("SELECT context FROM tasks")).scalar() == "projects"
            assert connection.execute(text("SELECT version FROM schema_version")).scalar() == 4
        assert len(list(tmp_path.glob("old.db.*.bak"))) == 1
    finally:
        db.close()


def test_future_schema_is_not_downgraded(tmp_path):
    import pytest
    engine = create_engine(f"sqlite:///{(tmp_path / 'future.db').as_posix()}")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE schema_version (version INTEGER NOT NULL)"))
            connection.execute(text("INSERT INTO schema_version VALUES (999)"))
        with pytest.raises(ValueError):
            DatabaseService(engine).create_tables()
        assert inspect(engine).get_table_names() == ["schema_version"]
    finally:
        engine.dispose()
