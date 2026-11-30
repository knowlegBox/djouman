"""Prépare les déplacements après une activité, sans appliquer de dates."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from PySide6.QtCore import QObject, QTimer, Signal
from services.planning import propose_adapted, schedule_snapshot


@dataclass
class PreparedPlan:
    first_day: date
    days: int
    proposals: list
    skipped: list
    expected: dict
    explanation: str


class AutomaticPlanning(QObject):
    changed = Signal()

    def __init__(self, service, monitor, parent=None):
        super().__init__(parent)
        self.service, self.monitor = service, monitor
        self.pending = None
        self.message = ''
        self.last_attempt = {}
        self.project_id = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.prepare)
        monitor.activity_detected.connect(self.consider)
        monitor.changed.connect(self.options_changed)

    def enabled(self):
        return self.monitor.enabled and self.monitor.settings.get('development_auto_proposals', True)

    def options_changed(self):
        if not self.enabled():
            self.timer.stop()
            if self.pending is not None:
                self.pending = None
                self.changed.emit()

    def consider(self, project_id):
        if not self.enabled() or self.pending is not None:
            return
        self.project_id = project_id
        # Regrouper les événements d'une même analyse sans retarder indéfiniment le calcul.
        if not self.timer.isActive():
            self.timer.start()

    def prepare(self, now=None):
        now = now or datetime.now()
        if not self.enabled() or self.pending is not None or self.project_id is None:
            return
        previous = self.last_attempt.get(self.project_id)
        if previous is not None and now - previous < timedelta(minutes=10):
            return
        self.last_attempt[self.project_id] = now
        self.message = ''
        try:
            tasks = self.service.get_all_tasks(horizon=now + timedelta(days=7))
            if self.service.last_sync_errors:
                raise ValueError('Proposition automatique suspendue : corrigez la synchronisation des projets.')
            hours, learned = self.monitor.hours()
            proposals, skipped = propose_adapted(tasks, now.date(), 7, hours,
                start_hour=9, end_hour=23, weekends=False, now=now, recent_project=self.project_id)
            if proposals:
                explanation = (f'Proposition automatique du {now:%d/%m à %H:%M}, pour les 7 prochains jours. '
                    + ('Horaires de développement observés. ' if learned else 'Plage de développement initiale. ')
                    + 'Activité récente : une heure est aussi réservée au développement. '
                    + 'Les créneaux attendent votre validation. ')
                self.pending = PreparedPlan(now.date(), 7, proposals, skipped,
                    {task.id: schedule_snapshot(task) for task, _, _ in proposals}, explanation)
        except (OSError, ValueError, RuntimeError) as error:
            self.message = str(error)
        self.changed.emit()

    def dismiss(self):
        self.pending = None
        if self.project_id is not None:
            self.last_attempt[self.project_id] = datetime.now()
        self.changed.emit()

    def stop(self):
        self.timer.stop()
        self.pending = None
