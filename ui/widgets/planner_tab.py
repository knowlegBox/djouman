from datetime import date, datetime, timedelta
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QComboBox, QTableWidget, QTableWidgetItem, QHeaderView)
from services.planning import tasks_in_period, overdue_tasks, FINISHED


class PlannerTab(QWidget):
    task_requested = Signal(object)

    def __init__(self, task_service, development_monitor=None):
        super().__init__()
        self.task_service = task_service
        self.development_monitor = development_monitor
        self.anchor = date.today()
        self.days = 1
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.heading = QLabel()
        self.heading.setStyleSheet('font-size: 22px; font-weight: bold;')
        bar.addWidget(self.heading)
        bar.addStretch()
        self.scope = QComboBox()
        for label, value in [('Les deux modes', 'all'), ('Personnel', 'personal'), ('Projets', 'projects')]:
            self.scope.addItem(label, value)
        self.scope.currentIndexChanged.connect(self.refresh_data)
        bar.addWidget(self.scope)
        for label, callback in [('Précédent', lambda: self.move(-1)), ('Aujourd’hui', self.go_today), ('Suivant', lambda: self.move(1))]:
            button = QPushButton(label)
            button.clicked.connect(callback)
            bar.addWidget(button)
        layout.addLayout(bar)
        suggest = QPushButton("Proposer un planning à valider")
        suggest.clicked.connect(self.suggest)
        layout.addWidget(suggest)
        if development_monitor is not None:
            from ui.widgets.development_panel import DevelopmentPanel
            self.development_panel = DevelopmentPanel(development_monitor, self)
            self.development_panel.suggest_requested.connect(lambda: self.suggest(adapted=True))
            layout.addWidget(self.development_panel)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(['Repère', 'Tâche', 'Mode', 'Domaine / Projet', 'Début prévu', 'Échéance', 'Statut'])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(self.open_task)
        layout.addWidget(self.table)
        footer = QHBoxLayout()
        footer.addWidget(QLabel('Double-cliquez pour planifier, modifier ou terminer une tâche.'))
        footer.addStretch()
        button = QPushButton('Ouvrir la tâche sélectionnée')
        button.clicked.connect(lambda: self.open_task(self.table.currentRow(), 0))
        footer.addWidget(button)
        layout.addLayout(footer)

    def set_period(self, days):
        self.days = days
        self.go_today()

    def go_today(self):
        self.anchor = date.today()
        if self.days == 7:
            self.anchor -= timedelta(days=self.anchor.weekday())
        self.refresh_data()

    def move(self, direction):
        self.anchor += timedelta(days=self.days * direction)
        self.refresh_data()

    def refresh_data(self, *_):
        tasks = self.task_service.get_all_tasks(horizon=datetime.combine(self.anchor + timedelta(days=self.days), datetime.min.time()))
        from services.planning import conflicts
        collisions = conflicts(tasks)
        scope = self.scope.currentData()
        if scope != 'all':
            tasks = [task for task in tasks if task.context == scope]
        scheduled = tasks_in_period(tasks, self.anchor, self.days)
        ids = {task.id for task in scheduled}
        overdue = [task for task in overdue_tasks(tasks, datetime.now()) if task.id not in ids]
        inbox = [task for task in tasks if task.status not in FINISHED and not task.start_date and not task.due_date]
        end = self.anchor + timedelta(days=self.days - 1)
        self.heading.setText(('Ma journée · ' + self.anchor.strftime('%d/%m/%Y')) if self.days == 1 else
                             f"Ma semaine · {self.anchor:%d/%m} — {end:%d/%m/%Y}")
        self.summary.setText(f'{len(scheduled)} tâche(s) sur la période · {len(overdue)} autre(s) échéance(s) dépassée(s) · {len(inbox)} tâche(s) sans date. '
                             'Les tâches sans date restent à planifier ; les deux modes partagent votre temps.')
        self.summary.setText(self.summary.text() + f' {len(collisions)} chevauchement(s) entre engagements.')
        self.summary.setToolTip('\n'.join(f'{a.title} / {b.title}' for a, b in collisions))
        if self.task_service.last_sync_errors:
            self.summary.setText(self.summary.text() + '\nSynchronisation interrompue : ' + self.task_service.last_sync_errors[0])
        rows = [('Période', task) for task in scheduled] + [('Échéance dépassée', task) for task in overdue] + [('À planifier', task) for task in inbox]
        self.table.setRowCount(len(rows))
        for row, (label, task) in enumerate(rows):
            values = [label, task.title, ('Personnel' if task.context == 'personal' else 'Projets') + (' · RDV' if task.kind == 'event' else ''),
                      task.domain if task.context == 'personal' else (task.project.name if task.project else 'Sans projet'),
                      task.start_date.strftime('%d/%m %H:%M') if task.start_date else '—',
                      task.due_date.strftime('%d/%m %H:%M') if task.due_date else '—', task.status_text]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value or '—')
                item.setData(Qt.UserRole, task.id)
                self.table.setItem(row, column, item)

    def suggest(self, _checked=False, adapted=False):
        from ui.plan_dialog import PlanDialog
        PlanDialog(self.task_service, self.anchor, self.days, self,
            development_monitor=self.development_monitor, adapted=adapted).exec()
        self.refresh_data()

    def open_task(self, row, _):
        if row >= 0 and self.table.item(row, 0):
            task = self.task_service.get_task(self.table.item(row, 0).data(Qt.UserRole))
            if task:
                self.task_requested.emit(task)
