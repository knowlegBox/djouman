from datetime import datetime, timedelta, date
from types import SimpleNamespace
import json
import pytest
from services.task_service import TaskService
from services.recurrence import occurrence_start
from services.planning import conflicts, propose
from services.project_metrics import project_metrics
from services.ai_service import AIService


def test_event_requires_valid_dates(db):
    service = TaskService(db)
    assert service.create_task('RDV', kind='event') is None
    task = service.create_task('RDV', kind='event', start_date=datetime(2026, 11, 24, 9), end_date=datetime(2026, 11, 24, 10))
    assert task is not None
    assert not service.update_task(task.id, end_date=datetime(2026, 11, 24, 8))
    assert service.get_task(task.id).end_date.hour == 10


def test_recurrence_is_idempotent_and_skip_is_persistent(db):
    service = TaskService(db)
    start = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    anchor = service.create_task('Sport', context='personal', start_date=start,
        end_date=start + timedelta(hours=1), recurrence='daily', recurrence_until=start + timedelta(days=3))
    tasks = service.get_all_tasks()
    assert len(tasks) == 4
    assert len(service.get_all_tasks()) == 4
    occurrence = next(task for task in tasks if task.id != anchor.id)
    assert service.update_task(occurrence.id, title='Sport déplacé', start_date=start + timedelta(hours=12), end_date=start + timedelta(hours=13))
    assert service.delete_task(occurrence.id)
    again = service.get_all_tasks()
    assert len(again) == 4
    assert service.get_task(occurrence.id).status == 'cancelled'


def test_stop_series_prevents_further_generation(db):
    service = TaskService(db)
    start = datetime.now()
    task = service.create_task('Quotidien', start_date=start, recurrence='daily')
    assert service.stop_series(task.id)
    assert len(service.get_all_tasks()) == 1


def test_editing_first_occurrence_does_not_change_series_template(db):
    service = TaskService(db)
    start = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    anchor = service.create_task('Original', start_date=start, recurrence='weekly', recurrence_until=start + timedelta(days=14))
    assert service.update_task(anchor.id, title='Première seulement', start_date=start + timedelta(hours=1))
    copies = [task for task in service.get_all_tasks() if task.id != anchor.id]
    assert len(copies) == 2
    assert all(task.title == 'Original' and task.start_date.hour == 9 for task in copies)


def test_stopping_series_cancels_generated_future_occurrences(db):
    service = TaskService(db)
    start = datetime.now() - timedelta(days=1)
    anchor = service.create_task('Répété', start_date=start, recurrence='daily', recurrence_until=start + timedelta(days=3))
    service.get_all_tasks()
    assert service.stop_series(anchor.id)
    tasks = service.get_all_tasks()
    assert all(task.status == 'cancelled' for task in tasks if task.start_date > datetime.now())


def test_monthly_recurrence_keeps_original_day():
    anchor = SimpleNamespace(start_date=datetime(2028, 1, 31, 10), recurrence='monthly')
    assert occurrence_start(anchor, 1) == datetime(2028, 2, 29, 10)
    assert occurrence_start(anchor, 2) == datetime(2028, 3, 31, 10)


def test_metrics_exclude_cancelled_events_and_personal(db, project):
    service = TaskService(db)
    service.create_task('Done', project_id=project.id, status='completed')
    service.create_task('Pending', project_id=project.id)
    service.create_task('Cancelled', project_id=project.id, status='cancelled')
    service.create_task('Personal', project_id=project.id, context='personal')
    row = project_metrics(service.get_all_tasks(), [project])[0]
    assert row['percent'] == 50 and row['total'] == 2
    assert project_metrics([], [project])[0]['percent'] is None


def test_proposal_avoids_events_lunch_and_deadline(db):
    service = TaskService(db)
    now = datetime(2026, 11, 23, 8)
    event = service.create_task('RDV', kind='event', start_date=now.replace(hour=9), end_date=now.replace(hour=11))
    task = service.create_task('A faire', duration=60, due_date=now.replace(hour=12))
    service.create_task('Sans estimation')
    service.create_task('Impossible', duration=600, due_date=now.replace(hour=10))
    proposals, skipped = propose(service.get_all_tasks(), date(2026, 11, 23), 1, now=now)
    assert [(t.id, start.hour, end.hour) for t, start, end in proposals] == [(task.id, 11, 12)]
    assert len(skipped) == 2
    assert not conflicts(service.get_all_tasks())


class Settings:
    def __init__(self, enabled=True): self.enabled = enabled
    def get(self, name, default=None): return self.enabled if name == 'ai_enabled' else default


class Vault:
    def get(self): return 'test-secret'


class Response:
    def __init__(self, body): self.body = json.dumps(body).encode()
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, limit): return self.body


def draft(**overrides):
    result = dict(title='Pharmacie', description='', context='personal', project_id=None, domain='Santé',
        kind='task', priority=2, duration=20, start_date=None, end_date=None, due_date='2026-11-24T18:00:00', location=None, questions=[])
    result.update(overrides); return result


def test_ai_structured_draft_is_validated_and_not_executed():
    captured = []
    def transport(request, timeout):
        captured.append(json.loads(request.data))
        return Response({'choices': [{'message': {'content': json.dumps(draft())}}]})
    result = AIService(Settings(), Vault(), transport).extract('Aller à la pharmacie demain', [], 'personal')
    assert result['due_date'] == datetime(2026, 11, 24, 18)
    assert captured[0]['response_format']['json_schema']['strict']
    assert 'test-secret' not in json.dumps(captured)


@pytest.mark.parametrize('changes', [{'project_id': 999}, {'duration': -1}, {'priority': True}, {'context': 'shell'}, {'start_date': 'not-a-date'}])
def test_ai_rejects_invalid_fields(changes):
    def transport(*args, **kwargs): return Response({'choices': [{'message': {'content': json.dumps(draft(**changes))}}]})
    with pytest.raises(ValueError): AIService(Settings(), Vault(), transport).extract('Une tâche', [], 'personal')


def test_disabled_ai_never_calls_network():
    def transport(*args, **kwargs): pytest.fail('Aucun appel réseau autorisé')
    with pytest.raises(ValueError): AIService(Settings(False), Vault(), transport).extract('Une tâche', [], 'personal')


def test_audio_is_multipart_and_explicit(tmp_path):
    audio = tmp_path / 'test.wav'; audio.write_bytes(b'RIFFtest')
    def transport(request, timeout):
        assert b'gpt-transcribe' in request.data
        assert b'RIFFtest' in request.data
        assert request.full_url == 'https://api.openai.com/v1/audio/transcriptions'
        return Response({'text': 'Créer une tâche'})
    assert AIService(Settings(), Vault(), transport).transcribe(audio) == 'Créer une tâche'


def test_ai_error_never_exposes_http_body_or_key():
    from urllib.error import HTTPError
    def transport(*args, **kwargs): raise HTTPError('https://api.openai.com', 401, 'test-secret', {}, None)
    with pytest.raises(ValueError) as error: AIService(Settings(), Vault(), transport).test_connection()
    assert 'test-secret' not in str(error.value)


def test_new_widgets_and_event_form(qapp, db):
    from services import ProjectService
    from ui.task_dialog import TaskDialog
    from ui.plan_dialog import PlanDialog
    service = TaskService(db)
    dialog = TaskDialog(service, ProjectService(db), default_context='personal')
    dialog.title_input.setText('Consultation')
    dialog.kind_combo.setCurrentIndex(dialog.kind_combo.findData('event'))
    dialog.save_task()
    assert service.get_all_tasks()[0].kind == 'event'
    plan = PlanDialog(service, date.today(), 7)
    assert plan.table.rowCount() == 0
    plan.close()


def test_capture_cannot_close_while_job_is_active(qapp, db):
    from services import ProjectService, SettingsService
    from ui.capture_dialog import CaptureDialog
    dialog = CaptureDialog(TaskService(db), ProjectService(db), SettingsService(), 'personal')
    dialog.show()
    dialog.job = SimpleNamespace(isRunning=lambda: True)
    dialog.reject()
    assert dialog.isVisible()
    dialog.job = None
    dialog.reject()
    assert not dialog.isVisible()


def test_key_configuration_keeps_secret_out_of_json(qapp, tmp_path):
    from services.settings_service import SettingsService
    from ui.widgets.ai_settings import AISettingsWidget
    class MemoryVault:
        value = None
        def get(self): return self.value
        def set(self, value): self.value = value
        def delete(self): self.value = None
    settings = SettingsService(tmp_path / 'settings.json'); vault = MemoryVault()
    widget = AISettingsWidget(settings, vault=vault)
    widget.key.setText('private-test-key')
    widget.save()
    assert vault.value == 'private-test-key'
    assert not widget.key.text()
    assert 'private-test-key' not in settings.config_path.read_text()
    widget.remove()
    assert vault.value is None


def test_worker_delivers_draft_to_review_before_cleanup(qapp, db, monkeypatch):
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QDialog
    from services import ProjectService, SettingsService
    from ui.capture_dialog import CaptureDialog
    from ui.task_dialog import TaskDialog
    visited = []
    monkeypatch.setattr(TaskDialog, 'exec', lambda self: visited.append(self.title_input.text()) or QDialog.Rejected)
    dialog = CaptureDialog(TaskService(db), ProjectService(db), SettingsService(), 'personal')
    data = draft(); data['due_date'] = datetime(2026, 11, 24, 18)
    dialog.run_job(lambda: data, dialog.review)
    loop = QEventLoop(); timer = QTimer(); timer.setInterval(10)
    timer.timeout.connect(lambda: loop.quit() if visited else None)
    timer.start(); QTimer.singleShot(3000, loop.quit); loop.exec(); timer.stop()
    assert visited == ['Pharmacie']
    assert dialog.job is None
    dialog.close()


def test_planning_applies_only_checked_slots(qapp, db):
    from PySide6.QtCore import Qt
    from ui.plan_dialog import PlanDialog
    service = TaskService(db)
    first = service.create_task('Première', duration=30)
    second = service.create_task('Deuxième', duration=30)
    day = date.today() + timedelta(days=1)
    while day.weekday() > 4: day += timedelta(days=1)
    dialog = PlanDialog(service, day, 1)
    assert len(dialog.proposals) == 2
    unchecked_id = dialog.proposals[1][0].id
    checked_id = dialog.proposals[0][0].id
    dialog.table.item(1, 0).setCheckState(Qt.Unchecked)
    dialog.apply()
    assert service.get_task(checked_id).start_date is not None
    assert service.get_task(unchecked_id).start_date is None


def test_planning_rechecks_new_appointment_conflict(qapp, db, monkeypatch):
    from ui.plan_dialog import PlanDialog
    from PySide6.QtWidgets import QMessageBox
    service = TaskService(db)
    task = service.create_task('À placer', duration=30)
    day = date.today() + timedelta(days=1)
    while day.weekday() > 4: day += timedelta(days=1)
    dialog = PlanDialog(service, day, 1)
    _, start, end = dialog.proposals[0]
    service.create_task('Nouveau rendez-vous', kind='event', start_date=start, end_date=end)
    messages = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args: messages.append(args))
    dialog.apply()
    assert service.get_task(task.id).start_date is None
    assert messages
    dialog.close()
