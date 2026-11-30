from datetime import datetime, timedelta
from types import SimpleNamespace
from ui.main_window import MainWindow
from ui.widgets.screen_blocker import TaskScreenBlocker


def test_reminder_obeys_snooze_and_can_reappear():
    task = SimpleNamespace(id=1, title="Test", status="pending", start_date=datetime.now() - timedelta(hours=1))
    shown = []
    window = SimpleNamespace(
        task_model=True, settings_service=SimpleNamespace(get=lambda key, default: 15 if key == "snooze_delay_minutes" else True),
        task_service=SimpleNamespace(get_all_tasks=lambda: [task]), active_blockers=[],
        notified_tasks={1: datetime.now() - timedelta(minutes=10)}, show_task_blocker=shown.append,
    )
    MainWindow.check_due_tasks(window)
    assert shown == []
    window.notified_tasks[1] -= timedelta(minutes=6)
    MainWindow.check_due_tasks(window)
    assert shown == [task]
    window.active_blockers = [SimpleNamespace(task=task)]
    MainWindow.on_blocker_dismissed(window, 1)
    assert window.active_blockers == []


def test_closing_blocker_notifies_once(qapp):
    calls = []
    blocker = TaskScreenBlocker(SimpleNamespace(id=1, title="Test", description=""), calls.append)
    blocker.show()
    blocker.close()
    assert calls == [1]
