from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox,
                               QCheckBox, QTableWidget, QTableWidgetItem, QMessageBox, QHeaderView)
from services.planning import propose, propose_adapted, schedule_snapshot, validate_schedule
from services.development_activity import is_development


class PlanDialog(QDialog):
    def __init__(self, service, first_day, days, parent=None, development_monitor=None, adapted=False, prepared_plan=None):
        super().__init__(parent)
        self.service, self.first_day, self.days = service, first_day, days
        self.development_monitor = development_monitor
        self.setWindowTitle('Proposition de planning · validation obligatoire')
        self.resize(1100, 550)
        layout = QVBoxLayout(self)
        notice = QLabel('Les propositions restent à valider. Le planning adapté peut déplacer les tâches futures flexibles. '
            'Les rendez-vous, créneaux fixes, répétitions et tâches en cours restent en place.')
        notice.setWordWrap(True); layout.addWidget(notice)
        self.adapted = QCheckBox('Adapter aux plages de développement et déplacer les tâches flexibles')
        self.adapted.setEnabled(development_monitor is not None)
        self.adapted.setChecked(adapted and development_monitor is not None)
        layout.addWidget(self.adapted)
        controls = QHBoxLayout()
        self.start = QSpinBox(); self.start.setRange(0, 22); self.start.setValue(9)
        self.end = QSpinBox(); self.end.setRange(1, 23); self.end.setValue(23 if self.adapted.isChecked() else 18)
        self.weekends = QCheckBox('Inclure samedi et dimanche')
        for label, widget in [('Début de journée', self.start), ('Fin de journée', self.end)]:
            controls.addWidget(QLabel(label)); controls.addWidget(widget)
        controls.addWidget(self.weekends)
        recalc = QPushButton('Recalculer'); recalc.clicked.connect(self.calculate); controls.addWidget(recalc)
        layout.addLayout(controls)
        self.table = QTableWidget(0, 6); self.table.setHorizontalHeaderLabels(['Valider', 'Tâche', 'Créneau actuel', 'Début proposé', 'Fin proposée', 'Motif'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table)
        self.details = QLabel(); self.details.setWordWrap(True); layout.addWidget(self.details)
        apply = QPushButton('Appliquer les créneaux cochés'); apply.clicked.connect(self.apply)
        layout.addWidget(apply)
        if prepared_plan is not None:
            refuse = QPushButton('Refuser cette proposition')
            refuse.clicked.connect(self.reject); layout.addWidget(refuse)
        self.adapted.toggled.connect(self.change_mode)
        if prepared_plan is None:
            self.calculate()
        else:
            self.show_proposals(prepared_plan.proposals, prepared_plan.skipped,
                prepared_plan.explanation, prepared_plan.expected)

    def change_mode(self, adapted):
        self.end.setValue(23 if adapted else 18)
        self.calculate()

    def calculate(self):
        if self.end.value() <= self.start.value():
            self.details.setText('La fin de journée doit suivre le début.'); self.proposals = []; self.table.setRowCount(0); return
        tasks = self.service.get_all_tasks()
        if self.service.last_sync_errors:
            self.proposals = []; self.table.setRowCount(0)
            self.details.setText('Synchronisation à corriger avant de planifier : ' + self.service.last_sync_errors[0]); return
        if self.adapted.isChecked():
            hours, learned = self.development_monitor.hours()
            self.proposals, skipped = propose_adapted(tasks, self.first_day, self.days, hours,
                self.start.value(), self.end.value(), self.weekends.isChecked(),
                recent_project=self.development_monitor.active_project())
            explanation = ('Horaires de code observés' if learned else 'Plage de code initiale') + ' : ' + ', '.join(f'{h} h' for h in hours) + '. '
            if self.development_monitor.active_project() is not None:
                explanation += 'Activité récente : la prochaine heure est aussi réservée au développement. '
        else:
            self.proposals, skipped = propose(tasks, self.first_day, self.days,
                self.start.value(), self.end.value(), self.weekends.isChecked())
            explanation = ''
        self.show_proposals(self.proposals, skipped, explanation)

    def show_proposals(self, proposals, skipped, explanation='', expected=None):
        self.proposals = proposals
        self.expected = expected if expected is not None else {task.id: schedule_snapshot(task) for task, _, _ in proposals}
        self.table.setRowCount(len(self.proposals))
        for row, (task, start, end) in enumerate(self.proposals):
            previous = task.start_date.strftime('%d/%m %H:%M') if task.start_date else 'Non planifiée'
            if task.start_date and task.end_date:
                previous += ' → ' + task.end_date.strftime('%H:%M')
            reason = 'Développement' if is_development(task) else 'Hors développement'
            if task.start_date:
                reason = 'Déplacement · ' + reason
            for col, text in enumerate(['', task.title, previous, start.strftime('%d/%m %H:%M'), end.strftime('%d/%m %H:%M'), reason]):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if col == 0:
                    item.setCheckState(Qt.Checked)
                self.table.setItem(row, col, item)
        self.details.setText(explanation + 'Pause de 12 h à 13 h ; marge de 10 minutes après chaque proposition.\n' +
                             '\n'.join(f'{task.title} : {reason}' for task, reason in skipped))

    def apply(self):
        selected = [proposal for row, proposal in enumerate(self.proposals)
            if self.table.item(row, 0).checkState() == Qt.Checked]
        tasks = self.service.get_all_tasks()
        try:
            if self.service.last_sync_errors:
                raise ValueError('Synchronisation à corriger avant de planifier.')
            validate_schedule(tasks, selected, getattr(self, 'expected', {}))
        except ValueError as error:
            QMessageBox.warning(self, 'Planning modifié', str(error)); return
        if not self.service.apply_schedule(selected, getattr(self, 'expected', {})):
            QMessageBox.warning(self, 'Enregistrement interrompu', self.service.last_error); return
        self.accept()
