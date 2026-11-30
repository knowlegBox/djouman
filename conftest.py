"""Tests isolés du profil utilisateur."""
import os
import tempfile
import pytest

_profile = tempfile.TemporaryDirectory(prefix="djouman-tests-")
os.environ["DJOUMAN_DATA_DIR"] = _profile.name
os.environ["QT_QPA_PLATFORM"] = "offscreen"


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def db():
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool
    from services.database import DatabaseService
    service = DatabaseService(create_engine("sqlite://", poolclass=StaticPool))
    service.create_tables()
    yield service
    service.close()


@pytest.fixture
def project(db, tmp_path):
    from models import Project
    with db.get_session() as session:
        project = Project(name="Test", local_path=str(tmp_path))
        session.add(project)
        session.commit()
        session.refresh(project)
        return project


@pytest.fixture(scope="session", autouse=True)
def cleanup_profile():
    yield
    from services.database import engine
    engine.dispose()
    _profile.cleanup()
