from datetime import datetime, timedelta
from types import SimpleNamespace
import json
import os
import pytest
from services.development_activity import DevelopmentActivity, ProjectCodeScanner
from services.planning import propose_adapted, schedule_snapshot, validate_schedule
from services.task_service import TaskService

NOW = datetime(2026, 11, 23, 8)


def task(identifier, **changes):
    fields = dict(id=identifier, title=f'Tâche {identifier}', context='personal', task_type='task',
        kind='task', status='pending', is_blocked=False, schedule_locked=False, series_id=None,
        recurrence='none', start_date=None, end_date=None, due_date=None, duration=60, priority=2, project_id=None)
    fields.update(changes)
    return SimpleNamespace(**fields)


def test_scanner_tracks_edits_creation_deletion_and_ignores_generated_files(tmp_path):
    source = tmp_path / 'main.py'; source.write_text('one')
    generated = tmp_path / 'node_modules'; generated.mkdir(); (generated / 'library.js').write_text('one')
    internal = tmp_path / '.djouman'; internal.mkdir(); (internal / 'tasks.json').write_text('{}')
    scanner = ProjectCodeScanner()
    assert scanner.scan([(1, str(tmp_path))]) == ({}, [])
    source.write_text('changed content')
    (generated / 'library.js').write_text('changed content')
    (internal / 'tasks.json').write_text('{"changed":true}')
    assert scanner.scan([(1, str(tmp_path))]) == ({1: 1}, [])
    assert scanner.scan([(1, str(tmp_path))]) == ({}, [])
    source.unlink()
    assert scanner.scan([(1, str(tmp_path))])[0] == {1: 1}
    (tmp_path / 'new.ts').write_text('new')
    assert scanner.scan([(1, str(tmp_path))])[0] == {1: 1}


def test_nested_projects_are_not_double_counted(tmp_path):
    child = tmp_path / 'child'; child.mkdir(); source = child / 'app.py'; source.write_text('first')
    roots = [(1, str(tmp_path)), (2, str(child))]
    scanner = ProjectCodeScanner(); scanner.scan(roots)
    source.write_text('second version')
    assert scanner.scan(roots)[0] == {2: 1}


def test_incomplete_scan_or_offline_path_never_creates_activity(tmp_path):
    source = tmp_path / 'a.py'; source.write_text('first')
    scanner = ProjectCodeScanner(max_entries=1)
    scanner.scan([(1, str(tmp_path))])
    (tmp_path / 'b.py').write_text('new')
    changes, warnings = scanner.scan([(1, str(tmp_path))])
    assert not changes and warnings
    assert scanner.scan([(1, str(tmp_path / 'missing'))])[0] == {}


def test_activity_is_minute_based_persistent_and_requires_repeated_days(tmp_path):
    store = DevelopmentActivity(tmp_path / 'activity.json')
    for days in (3, 2, 1):
        for minute in range(5):
            stamp = NOW.replace(hour=20, minute=minute) - timedelta(days=days)
            store.record(1, 'files', stamp)
            store.record(1, 'manual', stamp)
    assert store.preferred_hours(NOW) == [20]
    store.record(1, 'files', NOW); store.record(1, 'files', NOW)
    store.save()
    loaded = DevelopmentActivity(store.path)
    assert loaded.preferred_hours(NOW) == [20]
    assert loaded.minutes_today(NOW) == 1
    assert loaded.recent_project(NOW) == 1
    assert loaded.recent_project(NOW + timedelta(minutes=11)) is None
    assert not {'file', 'path', 'content'} & set(json.loads(store.path.read_text())['samples'][0])
    loaded.record(1, 'manual', NOW + timedelta(days=61))
    assert len(loaded.samples) == 1
    loaded.clear(); assert DevelopmentActivity(store.path).samples == {}


def test_one_short_change_is_not_a_habit(tmp_path):
    store = DevelopmentActivity(tmp_path / 'activity.json')
    for days in range(1, 7): store.record(1, 'files', NOW - timedelta(days=days))
    assert store.preferred_hours(NOW) == []


def test_corrupt_activity_is_not_overwritten(tmp_path):
    path = tmp_path / 'activity.json'; path.write_text('bad')
    store = DevelopmentActivity(path)
    with pytest.raises(ValueError): store.record(1, 'manual')
    assert path.read_text() == 'bad'
    store.clear(); assert not store.error


def test_adaptive_plan_moves_flexible_admin_and_places_dev_in_evening():
    dev = task(1, context='projects', task_type='feature')
    admin = task(2, start_date=NOW.replace(hour=20), end_date=NOW.replace(hour=21))
    appointment = task(3, kind='event', start_date=NOW.replace(hour=9), end_date=NOW.replace(hour=10))
    proposals, skipped = propose_adapted([dev, admin, appointment], NOW.date(), 1, [20, 21, 22], now=NOW)
    assert not skipped
    changes = {row.id: (start, end) for row, start, end in proposals}
    assert changes[1] == (NOW.replace(hour=20), NOW.replace(hour=21))
    assert changes[2] == (NOW.replace(hour=10), NOW.replace(hour=11))
    assert 3 not in changes
    assert admin.start_date.hour == 20  # L'aperçu n'écrit rien.
    validate_schedule([dev, admin, appointment], proposals, {row.id: schedule_snapshot(row) for row, _, _ in proposals}, now=NOW)


@pytest.mark.parametrize('protected', [dict(kind='event'), dict(schedule_locked=True), dict(status='in_progress'),
    dict(status='blocked'), dict(is_blocked=True), dict(series_id='series'), dict(recurrence='daily')])
def test_protected_slots_never_move(protected):
    fixed = task(1, start_date=NOW.replace(hour=20), end_date=NOW.replace(hour=21), **protected)
    dev = task(2, context='projects', task_type='bug')
    proposals, _ = propose_adapted([dev, fixed], NOW.date(), 1, [20, 21, 22], now=NOW)
    assert all(row.id != 1 for row, _, _ in proposals)
    assert next(start for row, start, _ in proposals if row.id == 2).hour >= 21


def test_task_without_replacement_keeps_old_slot_and_blocks_other_proposals():
    impossible = task(1, duration=120, start_date=NOW.replace(hour=20), end_date=NOW.replace(hour=22),
        due_date=NOW.replace(hour=9))
    dev = task(2, context='projects', task_type='feature', duration=60)
    proposals, skipped = propose_adapted([impossible, dev], NOW.date(), 1, [20, 21], now=NOW)
    assert not proposals
    assert {row.id for row, _ in skipped} == {1, 2}


def test_unchecking_required_move_prevents_overlapping_application():
    admin = task(1, start_date=NOW.replace(hour=20), end_date=NOW.replace(hour=21))
    dev = task(2, context='projects', task_type='feature')
    proposals, _ = propose_adapted([admin, dev], NOW.date(), 1, [20, 21], now=NOW)
    expected = {row.id: schedule_snapshot(row) for row, _, _ in proposals}
    with pytest.raises(ValueError, match='chevauchent'):
        validate_schedule([admin, dev], [row for row in proposals if row[0].id == 2], expected, now=NOW)


def test_adapted_plan_respects_deadline_lunch_and_weekends():
    dev = task(1, context='projects', task_type='feature', due_date=NOW.replace(hour=19))
    lunch = task(2, kind='event', start_date=NOW.replace(hour=9), end_date=NOW.replace(hour=12))
    admin = task(3)
    proposals, skipped = propose_adapted([dev, lunch, admin], NOW.date(), 1, [20, 21], now=NOW)
    assert {row.id for row, _ in skipped} == {1}
    assert next(start.hour for row, start, _ in proposals if row.id == 3) == 13
    assert not propose_adapted([admin], NOW.date() + timedelta(days=5), 1, [20], now=NOW)[0]


def test_commit_applies_all_moves_and_rejects_stale_data(db):
    service = TaskService(db)
    dev = service.create_task('Dev', context='projects', task_type='feature', duration=60)
    admin = service.create_task('Admin', context='personal', duration=60,
        start_date=NOW.replace(hour=20), end_date=NOW.replace(hour=21))
    proposals, _ = propose_adapted(service.get_all_tasks(), NOW.date(), 1, [20, 21], now=NOW)
    expected = {row.id: schedule_snapshot(row) for row, _, _ in proposals}
    assert service.apply_schedule(proposals, expected, now=NOW)
    assert service.get_task(dev.id).start_date.hour == 20
    assert service.get_task(admin.id).start_date.hour == 9
    assert not service.apply_schedule(proposals, expected, now=NOW)


def test_lock_is_synced_and_invalid_lock_is_rejected(db, project):
    service = TaskService(db)
    created = service.create_task('Fixed', project_id=project.id, schedule_locked=True)
    assert service.get_all_tasks()[0].schedule_locked
    assert not service.update_task(created.id, schedule_locked='false')
    assert service.get_task(created.id).schedule_locked


def test_project_schedule_is_published_and_preserves_metadata(db, project):
    service = TaskService(db)
    created = service.create_task('Dev', context='projects', project_id=project.id, duration=60, description='Keep me')
    proposals, _ = propose_adapted(service.get_all_tasks(), NOW.date(), 1, [20], now=NOW)
    expected = {row.id: schedule_snapshot(row) for row, _, _ in proposals}
    assert service.apply_schedule(proposals, expected, now=NOW), service.last_error
    updated = service.get_all_tasks()[0]
    assert updated.start_date == NOW.replace(hour=20)
    assert updated.description == 'Keep me'


def test_failed_project_write_leaves_database_schedule_unchanged(db, project, monkeypatch):
    from services.json_storage import JsonStorageService
    service = TaskService(db)
    created = service.create_task('Dev', project_id=project.id, duration=60)
    proposals, _ = propose_adapted(service.get_all_tasks(), NOW.date(), 1, [20], now=NOW)
    expected = {row.id: schedule_snapshot(row) for row, _, _ in proposals}
    def fail(*args, **kwargs): raise OSError('Disk failure')
    monkeypatch.setattr(JsonStorageService, '_atomic_write', fail)
    assert not service.apply_schedule(proposals, expected, now=NOW)
    assert service.get_task(created.id).start_date is None


def test_recent_code_activity_reserves_a_full_hour_for_the_active_project():
    now = NOW.replace(hour=10, minute=7)
    dev = task(1, context='projects', task_type='bug', project_id=42)
    other = task(2, context='projects', task_type='feature', project_id=99)
    admin = task(3, duration=30)
    proposals, _ = propose_adapted([dev, other, admin], now.date(), 1, [20, 21], now=now, recent_project=42)
    slots = {row.id: (start, end) for row, start, end in proposals}
    assert slots[1] == (now.replace(minute=15), now.replace(hour=11, minute=15))
    assert slots[2][0].hour >= 20
    assert slots[3][0] >= now.replace(hour=11, minute=15)


def finish_scan(monitor, qapp):
    from PySide6.QtCore import QEventLoop, QTimer
    if monitor.job is None: return
    loop = QEventLoop()
    timer = QTimer(); timer.setInterval(5)
    timer.timeout.connect(lambda: loop.quit() if monitor.job is None else None)
    timer.start(); QTimer.singleShot(3000, loop.quit); loop.exec(); timer.stop()
    assert monitor.job is None


def test_monitor_is_opt_in_and_manual_sessions_work_without_file_edits(qapp, tmp_path):
    from ui.development_monitor import DevelopmentMonitor
    from services.settings_service import SettingsService
    store = DevelopmentActivity(tmp_path / 'activity.json')
    project = SimpleNamespace(id=1, local_path=str(tmp_path), status='actif', name='Project')
    projects = SimpleNamespace(get_all_projects=lambda: [project])
    sessions = SimpleNamespace(get_active_session=lambda: None)
    settings = SettingsService(tmp_path / 'settings.json')
    monitor = DevelopmentMonitor(projects, sessions, settings, activity=store)
    try:
        monitor.poll()
        assert monitor.job is None and not store.samples
        monitor.set_manual_project(1)
        finish_scan(monitor, qapp)
        assert settings.get('development_tracking') is True
        assert monitor.active_project() == 1
        assert any(source == 'manual' for _, _, source in store.samples)
        monitor.set_manual_project(None)
        assert monitor.active_project() is None
        monitor.set_enabled(False)
        monitor.receive(({1: 1}, []))
        assert not any(source == 'files' for _, _, source in store.samples)
        assert monitor.clear()
        assert not store.samples
    finally:
        finish_scan(monitor, qapp); monitor.stop()


def test_active_task_timer_contributes_only_to_development_projects(qapp, tmp_path):
    from ui.development_monitor import DevelopmentMonitor
    from services.settings_service import SettingsService
    settings = SettingsService(tmp_path / 'settings.json')
    settings.set('development_tracking', True)
    active = SimpleNamespace(task=task(1, context='projects', task_type='feature', project_id=42))
    monitor = DevelopmentMonitor(SimpleNamespace(get_all_projects=lambda: []),
        SimpleNamespace(get_active_session=lambda: active), settings,
        activity=DevelopmentActivity(tmp_path / 'activity.json'))
    try:
        monitor.poll(); finish_scan(monitor, qapp)
        assert any(project == 42 and source == 'timer' for _, project, source in monitor.activity.samples)
        assert monitor.active_project() == 42
        monitor.activity.clear()
        active.task = task(2, context='personal', project_id=None)
        monitor.poll(); finish_scan(monitor, qapp)
        assert not monitor.activity.samples
    finally:
        finish_scan(monitor, qapp); monitor.stop()


def test_panel_and_adapted_dialog_show_and_apply_reviewable_moves(qapp, db, tmp_path):
    from services import ProjectService, WorkSessionService, SettingsService
    from ui.development_monitor import DevelopmentMonitor
    from ui.widgets.development_panel import DevelopmentPanel
    from ui.plan_dialog import PlanDialog
    from PySide6.QtCore import Qt
    service = TaskService(db)
    tomorrow = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    while tomorrow.weekday() >= 5: tomorrow += timedelta(days=1)
    dev = service.create_task('Code', duration=60)
    admin = service.create_task('Admin', duration=60, context='personal',
        start_date=tomorrow.replace(hour=20), end_date=tomorrow.replace(hour=21))
    monitor = DevelopmentMonitor(ProjectService(db), WorkSessionService(db), SettingsService(tmp_path / 'settings.json'),
        activity=DevelopmentActivity(tmp_path / 'activity.json'))
    panel = DevelopmentPanel(monitor)
    dialog = PlanDialog(service, tomorrow.date(), 1, development_monitor=monitor, adapted=True)
    try:
        assert 'Plage initiale' in panel.status.text()
        assert dialog.adapted.isChecked()
        assert dialog.table.columnCount() == 6
        assert {row.id for row, _, _ in dialog.proposals} == {dev.id, admin.id}
        assert service.get_task(admin.id).start_date.hour == 20
        dialog.apply()
        assert service.get_task(dev.id).start_date.hour == 20
        assert service.get_task(admin.id).start_date.hour == 9
    finally:
        dialog.close(); panel.close(); monitor.stop()


def test_new_fixed_task_option_is_persisted_in_the_form(qapp, db):
    from services import ProjectService
    from ui.task_dialog import TaskDialog
    service = TaskService(db)
    dialog = TaskDialog(service, ProjectService(db), default_context='personal')
    dialog.title_input.setText('Fixed task')
    dialog.schedule_locked.setChecked(True)
    dialog.save_task()
    saved = service.get_all_tasks()[0]
    assert saved.schedule_locked is True
    reloaded = TaskDialog(service, ProjectService(db), task=saved)
    assert reloaded.schedule_locked.isChecked()
    reloaded.close()


def test_failed_cross_project_publish_restores_previously_written_dates(db, tmp_path, monkeypatch):
    from services.project_service import ProjectService
    from services.json_storage import JsonStorageService
    projects = ProjectService(db)
    first_path = tmp_path / 'a'; first_path.mkdir()
    second_path = tmp_path / 'z'; second_path.mkdir()
    first = projects.create_project('A', local_path=str(first_path))
    second = projects.create_project('Z', local_path=str(second_path))
    service = TaskService(db)
    one = service.create_task('One', project_id=first.id, duration=30)
    two = service.create_task('Two', project_id=second.id, duration=30)
    proposals, _ = propose_adapted(service.get_all_tasks(), NOW.date(), 1, [20, 21], now=NOW)
    expected = {row.id: schedule_snapshot(row) for row, _, _ in proposals}
    write = JsonStorageService._atomic_write
    failed = []
    def fail_first_project(storage, data):
        if storage.project_path == first_path and not failed:
            failed.append(True)
            raise OSError('Disk failure')
        return write(storage, data)
    monkeypatch.setattr(JsonStorageService, '_atomic_write', fail_first_project)
    assert not service.apply_schedule(proposals, expected, now=NOW)
    assert failed
    assert all(row.start_date is None for row in service.get_all_tasks())


def test_database_migration_sets_existing_tasks_to_flexible(tmp_path):
    from sqlalchemy import create_engine, text
    from services.database import DatabaseService
    engine = create_engine('sqlite:///' + (tmp_path / 'old.db').as_posix())
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE tasks (id INTEGER PRIMARY KEY, title VARCHAR(255) NOT NULL)'))
        connection.execute(text("INSERT INTO tasks (title) VALUES ('Old task')"))
    service = DatabaseService(engine)
    try:
        service.create_tables()
        assert TaskService(service).get_all_tasks()[0].schedule_locked is False
    finally:
        service.close()


def test_expired_history_is_pruned_on_application_start(tmp_path):
    path = tmp_path / 'activity.json'
    path.write_text(json.dumps({'samples': [{'minute': '2000-01-01T20:00:00', 'project_id': 1, 'source': 'manual'}]}))
    store = DevelopmentActivity(path)
    assert not store.samples and not store.error
    assert json.loads(path.read_text())['samples'] == []


def test_running_timer_protects_a_task_even_if_status_is_still_pending(db):
    from services.work_session_service import WorkSessionService
    service = TaskService(db)
    created = service.create_task('Coding now', duration=60,
        start_date=NOW.replace(hour=20), end_date=NOW.replace(hour=21))
    sessions = WorkSessionService(db)
    assert sessions.start_session(created.id)
    proposals, _ = propose_adapted(service.get_all_tasks(), NOW.date(), 1, [21, 22], now=NOW)
    assert not proposals
    assert service.get_task(created.id).start_date.hour == 20
    sessions.stop_active_session()
