"""Suivi local asynchrone, actif seulement quand l'utilisateur l'active."""
from datetime import datetime
from PySide6.QtCore import QObject, QTimer, Signal
from services.development_activity import DevelopmentActivity, ProjectCodeScanner, is_development
from ui.async_job import AsyncJob


class DevelopmentMonitor(QObject):
    changed = Signal()
    activity_detected = Signal(int)

    def __init__(self, projects, sessions, settings, parent=None, activity=None):
        super().__init__(parent)
        self.projects, self.sessions, self.settings = projects, sessions, settings
        self.activity = activity or DevelopmentActivity()
        self.scanner = ProjectCodeScanner()
        self.manual_project = None
        self.job = None
        self.generation = 0
        self.reset_pending = False
        self.message = self.activity.error or ''
        self.enabled = bool(settings.get('development_tracking', False))
        self.timer = QTimer(self)
        self.timer.setInterval(30000)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        if self.enabled:
            QTimer.singleShot(0, self.poll)

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.generation += 1
        self.reset_pending = True
        self.settings.set('development_tracking', enabled)
        self.manual_project = None
        if self.job is None:
            self.scanner.reset()
            self.reset_pending = False
        self.changed.emit()
        if enabled:
            self.poll()

    def set_manual_project(self, project_id):
        self.manual_project = project_id
        if project_id is not None:
            if not self.enabled:
                self.set_enabled(True)
                self.manual_project = project_id
            self.poll()
        self.changed.emit()

    def set_auto_proposals(self, enabled):
        self.settings.set('development_auto_proposals', enabled)
        self.changed.emit()

    def active_project(self):
        if not self.enabled:
            return None
        if self.manual_project is not None:
            return self.manual_project
        active = self.sessions.get_active_session()
        if active and active.task and is_development(active.task):
            return active.task.project_id
        return self.activity.recent_project(sources={'files'})

    def hours(self):
        learned = self.activity.preferred_hours() if self.settings.get('development_use_habits', True) else []
        start = int(self.settings.get('development_start_hour', 20))
        end = int(self.settings.get('development_end_hour', 23))
        return learned or list(range(start, end)), bool(learned)

    def poll(self):
        if not self.enabled:
            return
        try:
            now = datetime.now()
            pruned = self.activity.prune(now)
            if self.manual_project is not None:
                self.activity.record(self.manual_project, 'manual', now)
            active = self.sessions.get_active_session()
            if active and active.task and active.task.project_id and is_development(active.task):
                self.activity.record(active.task.project_id, 'timer', now)
            if pruned or self.manual_project is not None or active and active.task and active.task.project_id and is_development(active.task):
                self.activity.save()
            self.changed.emit()
            project_id = self.active_project()
            if project_id is not None:
                self.activity_detected.emit(project_id)
        except (OSError, ValueError) as error:
            self.message = str(error); self.changed.emit()
            return
        if self.job is not None:
            return
        roots = [(project.id, project.local_path) for project in self.projects.get_all_projects()
            if project.local_path and project.status not in {'archivé', 'clôturé', 'closed'}]
        generation = self.generation
        self.job = AsyncJob(lambda: self.scanner.scan(roots), self)
        self.job.result_ready.connect(lambda result: self.receive(result) if generation == self.generation else None)
        self.job.failed.connect(self.failed)
        self.job.finished.connect(self.job.deleteLater)
        self.job.finished.connect(self.finished)
        self.job.start()

    def receive(self, result):
        if not self.enabled:
            return
        changes, warnings = result
        self.message = ' '.join(warnings)
        try:
            for project_id in changes:
                self.activity.record(project_id, 'files')
            if changes:
                self.activity.save()
                project_id = self.active_project()
                if project_id is not None:
                    self.activity_detected.emit(project_id)
        except (OSError, ValueError) as error:
            self.message = str(error)
        self.changed.emit()

    def failed(self, message):
        self.message = message
        self.changed.emit()

    def finished(self):
        self.job = None
        if not self.enabled or self.reset_pending:
            self.scanner.reset()
            self.reset_pending = False

    def clear(self):
        if self.job is not None:
            return False
        self.activity.clear()
        self.scanner.reset()
        self.message = ''
        self.changed.emit()
        return True

    def stop(self):
        self.timer.stop()
        self.enabled = False
        self.manual_project = None
