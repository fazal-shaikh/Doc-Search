"""Shared pytest fixtures using isolated temporary SQLite databases."""

import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

# Ensure backend/ is on sys.path regardless of where pytest is invoked from
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.database as db_module
from app.config import get_settings
from app.main import create_app
from app.services.bm25 import bm25_index
from app.services.semantic import semantic_service


@pytest.fixture()
def empty_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide a TestClient backed by a fresh, empty temporary SQLite database (semantic off for speed)."""
    db_file = tmp_path / "test_empty.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("ENABLE_SEMANTIC", "false")
    monkeypatch.setenv("SEED_ON_STARTUP", "false")
    get_settings.cache_clear()
    semantic_service.reset()

    test_engine = db_module.create_db_engine(f"sqlite:///{db_file.as_posix()}")
    test_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, class_=Session)
    monkeypatch.setattr(db_module, "engine", test_engine)
    monkeypatch.setattr(db_module, "SessionLocal", test_session_local)

    def override_get_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[db_module.get_db] = override_get_db

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    test_engine.dispose()
    bm25_index.rebuild([])
    semantic_service.reset()
    get_settings.cache_clear()


@pytest.fixture(scope="module")
def seeded_client(tmp_path_factory: pytest.TempPathFactory):
    """Provide a module-scoped TestClient with 15 seeded documents and semantic model enabled."""
    tmp_dir = tmp_path_factory.mktemp("seeded_db")
    db_file = tmp_dir / "test_seeded.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    old_db_url = os.environ.get("DATABASE_URL")
    old_semantic = os.environ.get("ENABLE_SEMANTIC")
    old_seed = os.environ.get("SEED_ON_STARTUP")

    os.environ["DATABASE_URL"] = db_url
    os.environ["ENABLE_SEMANTIC"] = "true"
    os.environ["SEED_ON_STARTUP"] = "true"
    get_settings.cache_clear()
    semantic_service.reset()

    orig_engine = db_module.engine
    orig_session_local = db_module.SessionLocal
    test_engine = db_module.create_db_engine(db_url)
    test_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, class_=Session)
    db_module.engine = test_engine
    db_module.SessionLocal = test_session_local

    def override_get_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[db_module.get_db] = override_get_db

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    test_engine.dispose()
    db_module.engine = orig_engine
    db_module.SessionLocal = orig_session_local
    bm25_index.rebuild([])
    semantic_service.reset()

    for key, val in (
        ("DATABASE_URL", old_db_url),
        ("ENABLE_SEMANTIC", old_semantic),
        ("SEED_ON_STARTUP", old_seed),
    ):
        if val is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = val
    get_settings.cache_clear()
