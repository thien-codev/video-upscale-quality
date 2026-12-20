"""Alembic migrations create the same schema as the ORM models (issue #12)."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy import create_engine

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_alembic_upgrade_head_matches_models():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from src.db import Base
    from src import models  # noqa: F401

    db_path = Path(tempfile.mkdtemp()) / "migrated.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_path}"}
    out = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR, env=env, capture_output=True, text=True,
    )
    assert out.returncode == 0, out.stderr

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.connect() as conn:
        # SQLite reflects UUID columns as NUMERIC, so compare tables, columns,
        # nullability and indexes but not column types.
        ctx = MigrationContext.configure(conn, opts={"compare_type": False})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], f"models and migrations differ: {diff}"
