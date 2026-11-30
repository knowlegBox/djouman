from datetime import datetime
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError
from models import Task, SubTask
from services.json_storage import JsonStorageService
from services.task_service import TaskService


def imported(db, project, tasks):
    storage = JsonStorageService(project.local_path)
    storage.write_data({"epics": [{"epic": "Livraison", "tasks": tasks}], "custom": "conservé"})
    service = TaskService(db)
    return storage, service, service.get_all_tasks()


def test_duplicate_titles_and_renaming_keep_identity(db, project):
    storage, service, tasks = imported(db, project, [{"title": "Même titre"}, {"title": "Même titre"}])
    assert len(tasks) == 2
    assert len({task.sync_id for task in tasks}) == 2
    for task in tasks:
        UUID(task.sync_id)
    uid = tasks[0].sync_id
    assert service.update_task(tasks[0].id, title="Renommée")
    again = service.get_all_tasks()
    assert len(again) == 2
    assert next(task for task in again if task.sync_id == uid).title == "Renommée"
    assert storage.read_data()["custom"] == "conservé"


def test_delete_does_not_resurrect(db, project):
    storage, service, tasks = imported(db, project, [{"title": "À supprimer"}])
    assert service.delete_task(tasks[0].id)
    assert service.get_all_tasks() == []
    assert storage.read_data()["epics"][0]["tasks"][0]["deleted"] is True


def test_json_only_priority_type_and_dates_are_imported(db, project):
    storage, service, tasks = imported(db, project, [{"title": "Test", "priority": "faible"}])
    with storage.transaction() as data:
        data["epics"][0]["tasks"][0].update(priority="élevé", type="bug", start_date="2026-11-23T10:00:00")
    task = service.get_all_tasks()[0]
    assert (task.priority, task.task_type, task.start_date) == (3, "bug", datetime(2026, 11, 23, 10))


def test_local_change_preserves_remote_changes_and_metadata(db, project):
    storage, service, tasks = imported(db, project, [{"title": "Test", "description": "Avant", "command": "echo test"}])
    with storage.transaction() as data:
        data["epics"][0]["tasks"][0]["description"] = "Modification distante"
    assert service.update_task(tasks[0].id, status="completed")
    task = service.get_all_tasks()[0]
    assert task.description == "Modification distante"
    assert task.is_completed
    node = storage.read_data()["epics"][0]["tasks"][0]
    assert node["command"] == "echo test"
    assert node["status"] == "completed"


def test_clearing_dates_is_exported(db, project):
    storage, service, tasks = imported(db, project, [{"title": "Test", "start_date": "2026-11-23T10:00:00"}])
    assert service.update_task(tasks[0].id, start_date=None, end_date=None, duration=None)
    assert storage.read_data()["epics"][0]["tasks"][0]["start_date"] is None


def test_create_is_published_and_external_delete_is_applied(db, project):
    service = TaskService(db)
    task = service.create_task("Nouvelle", project_id=project.id)
    assert task is not None
    storage = JsonStorageService(project.local_path)
    assert storage.get_tasks()[0]["id"] == task.sync_id
    with storage.transaction() as data:
        data["tasks"][0]["deleted"] = True
    assert service.get_all_tasks() == []


def test_legacy_database_task_is_associated_once(db, project):
    with db.get_session() as session:
        task = Task(title="Ancienne", project_id=project.id)
        session.add(task)
        session.commit()
        old_id = task.id
    storage, service, tasks = imported(db, project, [{"title": "Ancienne"}])
    assert len(tasks) == 1 and tasks[0].id == old_id
    assert service.get_all_tasks()[0].sync_id == tasks[0].sync_id


def test_subtask_reopen_dates_and_local_delete(db, project):
    storage, service, tasks = imported(db, project, [{"title": "Test", "subtasks": [
        {"title": "Étape", "status": "completed", "duration": 30, "start_date": "2026-11-23T10:00:00"}]}])
    with storage.transaction() as data:
        data["epics"][0]["tasks"][0]["subtasks"][0]["status"] = "pending"
    task = service.get_all_tasks()[0]
    st = task.subtasks[0]
    assert not st.is_completed
    assert st.end_date == datetime(2026, 11, 23, 10, 30)
    with db.get_session() as session:
        session.delete(session.get(SubTask, st.id))
        session.commit()
    assert service.sync_subtasks_to_json(task.id)
    assert service.get_all_tasks()[0].subtasks == []


def test_remote_subtask_change_survives_local_other_subtask_edit(db, project):
    storage, service, tasks = imported(db, project, [{"title": "Test", "subtasks": [{"title": "A"}, {"title": "B"}]}])
    with storage.transaction() as data:
        data["epics"][0]["tasks"][0]["subtasks"][1]["status"] = "completed"
    with db.get_session() as session:
        st_id = next(st.id for st in tasks[0].subtasks if st.title == "A")
        session.get(SubTask, st_id).is_completed = True
        session.commit()
    assert service.sync_subtasks_to_json(tasks[0].id)
    assert all(st.is_completed for st in service.get_all_tasks()[0].subtasks)


def test_invalid_document_rolls_back_without_overwriting(db, project):
    storage, service, tasks = imported(db, project, [{"title": "Test"}])
    storage.file_path.write_text('{"tasks": [', encoding="utf-8")
    assert not service.update_task(tasks[0].id, title="Perdu")
    assert service.get_task(tasks[0].id).title == "Test"
    assert storage.file_path.read_text(encoding="utf-8") == '{"tasks": ['


def test_document_replays_after_database_commit_failure(db, project, monkeypatch):
    from sqlalchemy.orm import Session
    commit = Session.commit
    def fail_once(session):
        monkeypatch.setattr(Session, "commit", commit)
        raise SQLAlchemyError("Interruption simulée")
    monkeypatch.setattr(Session, "commit", fail_once)
    service = TaskService(db)
    assert service.create_task("Récupérable", project_id=project.id) is None
    assert [task.title for task in service.get_all_tasks()] == ["Récupérable"]


def test_creating_same_title_does_not_overwrite_existing(db, project):
    service = TaskService(db)
    first = service.create_task("Même titre", project_id=project.id)
    second = service.create_task("Même titre", project_id=project.id)
    assert first is not None and second is not None
    assert first.sync_id != second.sync_id
    assert len(service.get_all_tasks()) == 2


def test_subtask_operations_roll_back_on_invalid_json(db, project):
    storage, service, tasks = imported(db, project, [{"title": "Test", "subtasks": [{"title": "Étape"}]}])
    task_id = tasks[0].id
    st_id = tasks[0].subtasks[0].id
    storage.file_path.write_text("{", encoding="utf-8")
    assert not service.create_subtask(task_id, "Ne pas ajouter")
    assert not service.update_subtask(st_id, is_completed=True)
    assert not service.delete_subtask(st_id)
    task = service.get_task(task_id)
    assert len(task.subtasks) == 1
    assert not task.subtasks[0].is_completed


def test_subtask_edits_publish_parent_bounds_and_survive_reload(db, project):
    service = TaskService(db)
    task = service.create_task("Test", project_id=project.id)
    assert service.create_subtask(task.id, "Étape", start_date=datetime(2026, 11, 23, 10), duration=45)
    reloaded = service.get_all_tasks()[0]
    assert reloaded.end_date == datetime(2026, 11, 23, 10, 45)
    assert service.update_subtask(reloaded.subtasks[0].id, is_completed=True)
    assert service.get_all_tasks()[0].subtasks[0].is_completed
    assert service.delete_subtask(reloaded.subtasks[0].id)
    assert service.get_all_tasks()[0].subtasks == []


def test_copied_project_documents_have_independent_sqlite_entries(db, project, tmp_path):
    from models import Project
    storage, service, tasks = imported(db, project, [{"title": "Copiée", "subtasks": [{"title": "Étape"}]}])
    other_path = tmp_path / "copy"
    other_path.mkdir()
    JsonStorageService(other_path).write_data(storage.read_data())
    with db.get_session() as session:
        session.add(Project(name="Copie", local_path=str(other_path)))
        session.commit()
    assert len(service.get_all_tasks()) == 2


def test_invalid_project_does_not_block_other_projects(db, project, tmp_path):
    from models import Project
    storage, service, tasks = imported(db, project, [{"title": "Conserver"}])
    storage.file_path.write_text("{", encoding="utf-8")
    other_path = tmp_path / "other"
    other_path.mkdir()
    JsonStorageService(other_path).write_data({"tasks": [{"title": "Autre"}]})
    with db.get_session() as session:
        session.add(Project(name="Autre", local_path=str(other_path)))
        session.commit()
    assert {task.title for task in service.get_all_tasks()} == {"Conserver", "Autre"}
    assert service.last_sync_errors


def test_move_to_invalid_destination_preserves_source(db, project, tmp_path):
    from models import Project
    storage, service, tasks = imported(db, project, [{"title": "À déplacer"}])
    destination = tmp_path / "destination"
    broken = JsonStorageService(destination)
    broken.djouman_dir.mkdir(parents=True)
    broken.file_path.write_text("{", encoding="utf-8")
    with db.get_session() as session:
        other = Project(name="Destination", local_path=str(destination))
        session.add(other)
        session.commit()
        other_id = other.id
    assert not service.update_task(tasks[0].id, project_id=other_id)
    assert not storage.read_data()["epics"][0]["tasks"][0].get("deleted", False)
    assert service.get_task(tasks[0].id).project_id == project.id


def test_move_preserves_subtasks_and_does_not_resurrect_source(db, project, tmp_path):
    from models import Project
    storage, service, tasks = imported(db, project, [{"title": "À déplacer", "subtasks": [{"title": "Étape"}]}])
    destination = tmp_path / "destination"
    destination.mkdir()
    with db.get_session() as session:
        other = Project(name="Destination", local_path=str(destination))
        session.add(other)
        session.commit()
        other_id = other.id
    assert service.update_task(tasks[0].id, project_id=other_id)
    reloaded = service.get_all_tasks()
    assert len(reloaded) == 1
    assert reloaded[0].project_id == other_id
    assert reloaded[0].subtasks[0].title == "Étape"
    assert storage.read_data()["epics"][0]["tasks"][0]["deleted"]
