from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.autogenerate import compare_metadata
from sqlalchemy import inspect, text
from app.db import Base, engine


def test_explicit_migration_roundtrip_matches_models():
    Base.metadata.drop_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")
    assert "user_roles" in inspect(engine).get_table_names()
    with engine.connect() as connection:
        differences = compare_metadata(
            MigrationContext.configure(connection), Base.metadata
        )
        assert differences == []
    command.downgrade(cfg, "base")
    assert "customers" not in inspect(engine).get_table_names()
    command.upgrade(cfg, "head")
