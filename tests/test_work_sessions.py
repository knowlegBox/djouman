from unittest.mock import Mock
from models import Task
from services.work_session_service import WorkSessionService


def test_sessions_close_and_loaded_relations_remain_accessible(db, project, monkeypatch):
    with db.get_session() as session:
        task = Task(title="Travail", project_id=project.id)
        session.add(task)
        session.commit()
        task_id = task.id
    original = db.get_session
    opened = []
    def tracked():
        session = original()
        session.close = Mock(wraps=session.close)
        opened.append(session)
        return session
    monkeypatch.setattr(db, "get_session", tracked)
    service = WorkSessionService(db)
    active = service.start_session(task_id)
    assert active.task.project.name == "Test"
    assert service.get_active_session().task.title == "Travail"
    assert service.get_task_total_time(task_id) >= 0
    assert service.get_project_total_time(project.id) >= 0
    assert service.get_task_sessions(task_id)[0].id == active.id
    assert service.stop_active_session().end_time is not None
    assert all(session.close.called for session in opened)


def test_invalid_task_does_not_stop_active_session(db, project):
    with db.get_session() as session:
        task = Task(title="Travail", project_id=project.id)
        session.add(task)
        session.commit()
        task_id = task.id
    service = WorkSessionService(db)
    active = service.start_session(task_id)
    assert service.start_session(99999) is None
    assert service.get_active_session().id == active.id
