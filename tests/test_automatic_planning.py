"""Les propositions automatiques attendent toujours une décision explicite."""
from datetime import datetime, timedelta
from types import SimpleNamespace
import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QDialog
from services.task_service import TaskService
from services.settings_service import SettingsService
from ui.automatic_planning import AutomaticPlanning
from ui.plan_dialog import PlanDialog


class Monitor(QObject):
    changed = Signal()
    activity_detected = Signal(int)
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.enabled = True
    def hours(self): return [20, 21, 22], False
    def active_project(self): return 1


def setup_planner(db, tmp_path):
    service = TaskService(db)
    now = datetime.now()
    day = (now + timedelta(days=1)).replace(hour=20, minute=0, second=0, microsecond=0)
    while day.weekday() >= 5: day += timedelta(days=1)
    dev = service.create_task('Code', duration=60)
    admin = service.create_task('Administratif', context='personal', duration=60,
        start_date=day, end_date=day + timedelta(hours=1))
    monitor = Monitor(SettingsService(tmp_path / 'settings.json'))
    planner = AutomaticPlanning(service, monitor)
    return planner, service, dev, admin, now


def test_detection_automatically_prepares_but_never_applies(qapp, db, tmp_path):
    from PySide6.QtCore import QEventLoop, QTimer
    planner, service, dev, admin, now = setup_planner(db, tmp_path)
    before = service.get_task(admin.id).start_date
    loop = QEventLoop()
    planner.changed.connect(loop.quit)
    planner.monitor.activity_detected.emit(1)
    QTimer.singleShot(3000, loop.quit); loop.exec()
    assert planner.pending is not None
    assert any(row.id == admin.id for row, _, _ in planner.pending.proposals)
    assert service.get_task(admin.id).start_date == before
    assert service.get_task(dev.id).start_date is None
    planner.stop()


def test_review_keeps_the_prepared_plan_and_only_explicit_validation_writes(qapp, db, tmp_path, monkeypatch):
    planner, service, dev, admin, now = setup_planner(db, tmp_path)
    planner.project_id = 1; planner.prepare(now)
    pending = planner.pending
    assert pending
    dialog = PlanDialog(service, pending.first_day, pending.days, development_monitor=planner.monitor,
        adapted=True, prepared_plan=pending)
    try:
        assert dialog.proposals is pending.proposals
        assert dialog.expected == pending.expected
        assert 'automatique' in dialog.details.text()
        assert service.get_task(dev.id).start_date is None
        dialog.apply()
        assert dialog.result() == QDialog.Accepted
        assert service.get_task(dev.id).start_date is not None
        assert service.get_task(admin.id).start_date != admin.start_date
    finally:
        dialog.close(); planner.stop()


def test_refusal_changes_no_dates_and_prevents_immediate_repeat(qapp, db, tmp_path):
    planner, service, dev, admin, now = setup_planner(db, tmp_path)
    planner.project_id = 1; planner.prepare(now)
    assert planner.pending
    planner.dismiss()
    assert planner.pending is None
    assert service.get_task(dev.id).start_date is None
    assert service.get_task(admin.id).start_date == admin.start_date
    planner.consider(1); planner.timer.stop(); planner.prepare(datetime.now() + timedelta(minutes=1))
    assert planner.pending is None
    planner.stop()


@pytest.mark.parametrize('tracking,automatic', [(False, True), (True, False)])
def test_disabled_tracking_or_automatic_option_prevents_preparation(qapp, db, tmp_path, tracking, automatic):
    planner, service, dev, admin, now = setup_planner(db, tmp_path)
    planner.monitor.enabled = tracking
    planner.monitor.settings.set('development_auto_proposals', automatic)
    planner.consider(1)
    assert not planner.timer.isActive()
    planner.project_id = 1; planner.prepare(now)
    assert planner.pending is None
    assert service.get_task(dev.id).start_date is None
    planner.stop()


def test_new_activity_does_not_replace_a_plan_under_review(qapp, db, tmp_path):
    planner, _, _, _, now = setup_planner(db, tmp_path)
    planner.project_id = 1; planner.prepare(now)
    pending = planner.pending
    assert pending
    planner.consider(2)
    planner.prepare(now + timedelta(hours=1))
    assert planner.pending is pending
    assert planner.project_id == 1
    planner.monitor.enabled = False
    planner.monitor.changed.emit()
    assert planner.pending is None
    planner.stop()


def test_stale_automatic_proposal_cannot_be_applied(qapp, db, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    planner, service, dev, admin, now = setup_planner(db, tmp_path)
    planner.project_id = 1; planner.prepare(now)
    pending = planner.pending
    assert pending
    dialog = PlanDialog(service, pending.first_day, pending.days, development_monitor=planner.monitor,
        adapted=True, prepared_plan=pending)
    assert service.update_task(admin.id, schedule_locked=True)
    warnings = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args: warnings.append(args))
    try:
        dialog.apply()
        assert warnings
        assert service.get_task(dev.id).start_date is None
        assert service.get_task(admin.id).start_date == admin.start_date
    finally:
        dialog.close(); planner.stop()


def test_disabling_auto_option_discards_pending_without_moving(qapp, db, tmp_path):
    planner, service, dev, admin, now = setup_planner(db, tmp_path)
    planner.project_id = 1; planner.prepare(now)
    assert planner.pending
    planner.monitor.settings.set('development_auto_proposals', False)
    planner.monitor.changed.emit()
    assert planner.pending is None
    assert service.get_task(dev.id).start_date is None
    planner.stop()


def test_global_notice_opens_the_pending_plan_and_refusal_keeps_dates(qapp, monkeypatch):
    from services.database import DatabaseService
    from ui.main_window import MainWindow
    DatabaseService().create_tables()
    window = MainWindow()
    service = window.task_service
    created = service.create_task('Automatic review UI test', duration=30)
    try:
        window.development_monitor.enabled = True
        window.automatic_planning.project_id = 1
        window.automatic_planning.prepare()
        assert window.automatic_planning.pending
        assert not window.automatic_review_button.isHidden()
        assert not window.automatic_refuse_button.isHidden()
        pending = window.automatic_planning.pending
        visited = []
        def reject(dialog):
            visited.append(dialog.proposals is pending.proposals)
            return QDialog.Rejected
        monkeypatch.setattr(PlanDialog, 'exec', reject)
        window.review_automatic_plan()
        assert visited == [True]
        assert window.automatic_planning.pending is None
        assert window.automatic_review_button.isHidden()
        assert service.get_task(created.id).start_date is None
    finally:
        window.development_monitor.stop()
        service.delete_task(created.id)
        window.close()
