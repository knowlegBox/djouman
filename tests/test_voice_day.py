"""Parcours vocal de la journée : conservation, extraction multiple et sauvegarde."""
from datetime import datetime
import json
from pathlib import Path
from types import SimpleNamespace
import wave

import pytest
from PySide6.QtCore import QEventLoop, QTimer, Qt

from services import ProjectService, TaskService
from services.ai_service import AIService
from tests.test_organizer import Settings, Vault, Response, draft
from ui.capture_dialog import CaptureDialog


def day_drafts(project_id=None):
    return [draft(title='Courses', task_type='task', start_date='2026-11-29T09:00:00',
                  end_date='2026-11-29T09:30:00', duration=30),
            draft(title='Corriger la connexion', context='projects', task_type='bug', domain=None,
                  project_id=project_id, start_date='2026-11-29T20:00:00',
                  end_date='2026-11-29T21:00:00', duration=60)]


def parsed_drafts(project_id=None):
    body = {'tasks': day_drafts(project_id)}
    service = AIService(Settings(), Vault(), lambda *a, **kw: Response(
        {'choices': [{'message': {'content': json.dumps(body)}}]}))
    return service.extract_tasks('Courses à 9 h puis corriger le bug à 20 h',
        [SimpleNamespace(id=project_id, name='Djouman')] if project_id else [], 'personal')


def test_multiple_drafts_keep_hours_modes_and_project():
    tasks = parsed_drafts(7)
    assert len(tasks) == 2
    assert tasks[0]['context'] == 'personal'
    assert tasks[0]['start_date'] == datetime(2026, 11, 29, 9)
    assert tasks[1]['context'] == 'projects'
    assert tasks[1]['project_id'] == 7
    assert tasks[1]['task_type'] == 'bug'
    assert tasks[1]['end_date'] == datetime(2026, 11, 29, 21)


@pytest.mark.parametrize('body', [[], {'tasks': {}}, {'tasks': day_drafts() * 16},
    {'tasks': [draft(task_type='shell')]}, {'tasks': [draft(task_type='task', project_id=999)]},
    {'tasks': [draft(task_type='task', start_date='2026-11-29T10:00:00', end_date='2026-11-29T09:00:00')]}])
def test_invalid_batch_is_rejected_as_a_whole(body):
    service = AIService(Settings(), Vault(), lambda *a, **kw: Response(
        {'choices': [{'message': {'content': json.dumps(body)}}]}))
    with pytest.raises(ValueError, match='valide'):
        service.extract_tasks('Ma journée', [], 'personal')


def test_truncated_batch_is_not_saved():
    service = AIService(Settings(), Vault(), lambda *a, **kw: Response(
        {'choices': [{'finish_reason': 'length', 'message': {'content': json.dumps({'tasks': day_drafts()})}}]}))
    with pytest.raises(ValueError): service.extract_tasks('Ma journée', [], 'personal')


@pytest.mark.parametrize('end,duration', [(None, 30), ('2026-11-29T09:30:00', None)])
def test_schedule_completes_end_or_duration(end, duration):
    body = {'tasks': [draft(task_type='task', start_date='2026-11-29T09:00:00',
                            end_date=end, duration=duration)]}
    service = AIService(Settings(), Vault(), lambda *a, **kw: Response(
        {'choices': [{'message': {'content': json.dumps(body)}}]}))
    task = service.extract_tasks('Courses à 9 h pendant 30 minutes', [], 'personal')[0]
    assert task['end_date'] == datetime(2026, 11, 29, 9, 30)
    assert task['duration'] == 30


def test_save_selection_retries_without_duplicates(qapp, db, project, monkeypatch):
    service = TaskService(db)
    dialog = CaptureDialog(service, ProjectService(db), Settings(), 'personal')
    dialog.show_drafts(parsed_drafts(project.id))
    real_create = service.create_task
    fail_second = [True]
    def create(**fields):
        if fields['context'] == 'projects' and fail_second[0]:
            service.last_error = 'Dossier indisponible'
            return None
        return real_create(**fields)
    monkeypatch.setattr(service, 'create_task', create)
    notifications = []
    dialog.tasks_saved.connect(lambda: notifications.append(True))
    dialog.save_selected()
    assert dialog.saved_rows == {0}
    assert 'Dossier indisponible' in dialog.status.text()
    fail_second[0] = False
    dialog.save_selected()
    dialog.save_selected()
    tasks = service.get_all_tasks()
    assert len(tasks) == 2
    assert {task.context for task in tasks} == {'personal', 'projects'}
    assert next(task for task in tasks if task.context == 'projects').project_id == project.id
    assert len(notifications) == 2
    assert (Path(project.local_path) / '.djouman' / 'tasks.json').exists()
    dialog.close()


def test_unchecked_task_is_not_saved(qapp, db):
    service = TaskService(db)
    dialog = CaptureDialog(service, ProjectService(db), Settings(), 'personal')
    dialog.show_drafts(parsed_drafts())
    dialog.table.item(1, 0).setCheckState(Qt.Unchecked)
    dialog.save_selected()
    assert [task.title for task in service.get_all_tasks()] == ['Courses']
    dialog.close()


def fake_recording(dialog):
    dialog.rate = 16000
    (Path(dialog.storage.name) / 'recording.pcm').write_bytes(b'\0\0' * 1600)
    dialog.audio = SimpleNamespace(stop=lambda: None, deleteLater=lambda: None)
    dialog.raw = SimpleNamespace(close=lambda: None)


def test_stop_record_chains_transcription_and_detection(qapp, db, tmp_path, monkeypatch):
    service = TaskService(db)
    dialog = CaptureDialog(service, ProjectService(db), Settings(), 'personal')
    dialog.recordings_dir = tmp_path / 'recordings'
    calls = []
    class FakeAI:
        def __init__(self, settings): pass
        def transcribe(self, filename):
            assert Path(filename).exists()
            calls.append('transcribe')
            return 'Courses à 9 h puis corriger le bug à 20 h'
        def extract_tasks(self, text, projects, context):
            calls.append('extract')
            return parsed_drafts()
    monkeypatch.setattr('ui.capture_dialog.AIService', FakeAI)
    fake_recording(dialog)
    dialog.stop_record()
    loop = QEventLoop()
    timer = QTimer(); timer.setInterval(10)
    timer.timeout.connect(lambda: loop.quit() if dialog.table.rowCount() == 2 and dialog.job is None else None)
    timer.start(); QTimer.singleShot(3000, loop.quit); loop.exec(); timer.stop()
    assert calls == ['transcribe', 'extract']
    assert dialog.table.rowCount() == 2
    assert dialog.save_button.isEnabled()
    assert service.get_all_tasks() == []
    audio = Path(dialog.filename)
    assert str(audio) in dialog.audio_path.text()
    with wave.open(str(audio)) as stream:
        assert stream.getnframes() == 1600
    assert audio.with_suffix('.txt').read_text(encoding='utf-8') == dialog.text.toPlainText()
    dialog.close()
    assert audio.exists()


def test_close_preserves_recording_without_network(qapp, db, tmp_path, monkeypatch):
    dialog = CaptureDialog(TaskService(db), ProjectService(db), Settings(), 'personal')
    dialog.recordings_dir = tmp_path
    monkeypatch.setattr(dialog, 'transcribe', lambda: pytest.fail('Envoi à la fermeture'))
    fake_recording(dialog)
    dialog.reject()
    assert Path(dialog.filename).exists()
    assert not Path(dialog.storage.name).exists()
