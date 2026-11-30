from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QGroupBox, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox,
    QComboBox, QPushButton, QSpinBox)


class DevelopmentPanel(QGroupBox):
    suggest_requested = Signal()

    def __init__(self, monitor, parent=None):
        super().__init__('Développement et planning local', parent)
        self.monitor = monitor
        layout = QVBoxLayout(self)
        self.enabled = QCheckBox('Activer le suivi local des dossiers des projets enregistrés')
        self.enabled.setChecked(monitor.enabled)
        layout.addWidget(self.enabled)
        notice = QLabel('Suivi pendant que Djouman est ouvert : dates de modification des fichiers, minuteur et sessions déclarées. '
            'Les modifications sont des indices, y compris celles produites par des outils. Aucun contenu source ni frappe clavier enregistré. Historique local de 60 jours.')
        notice.setWordWrap(True); layout.addWidget(notice)
        row = QHBoxLayout()
        self.project = QComboBox()
        row.addWidget(QLabel('Projet')); row.addWidget(self.project, 1)
        self.manual = QPushButton('Je développe'); self.manual.setCheckable(True); row.addWidget(self.manual)
        refresh = QPushButton('Actualiser les projets'); row.addWidget(refresh)
        layout.addLayout(row)
        hours = QHBoxLayout()
        hours.addWidget(QLabel('Plage de développement initiale'))
        self.start = QSpinBox(); self.start.setRange(0, 22)
        self.start.setValue(int(monitor.settings.get('development_start_hour', 20)))
        self.end = QSpinBox(); self.end.setRange(1, 23)
        self.end.setValue(int(monitor.settings.get('development_end_hour', 23)))
        hours.addWidget(self.start); hours.addWidget(QLabel('h à')); hours.addWidget(self.end); hours.addWidget(QLabel('h'))
        layout.addLayout(hours)
        self.habits = QCheckBox('Utiliser mes horaires observés quand ils sont suffisamment réguliers')
        self.habits.setChecked(monitor.settings.get('development_use_habits', True)); layout.addWidget(self.habits)
        self.auto_proposals = QCheckBox('Préparer automatiquement les déplacements · validation obligatoire')
        self.auto_proposals.setChecked(monitor.settings.get('development_auto_proposals', True))
        self.auto_proposals.toggled.connect(monitor.set_auto_proposals)
        layout.addWidget(self.auto_proposals)
        self.status = QLabel(); self.status.setWordWrap(True); layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.suggest = QPushButton('Proposer un planning adapté au développement')
        self.clear = QPushButton('Effacer l’historique local')
        actions.addWidget(self.suggest); actions.addWidget(self.clear); layout.addLayout(actions)
        self.enabled.toggled.connect(monitor.set_enabled)
        self.manual.toggled.connect(self.toggle_manual)
        refresh.clicked.connect(self.load_projects)
        self.start.valueChanged.connect(self.save_hours); self.end.valueChanged.connect(self.save_hours)
        self.habits.toggled.connect(self.save_hours)
        self.suggest.clicked.connect(self.suggest_requested)
        self.clear.clicked.connect(self.clear_history)
        monitor.changed.connect(self.refresh)
        self.load_projects()
        self.refresh()

    def load_projects(self):
        selected = self.project.currentData()
        self.project.clear()
        for project in self.monitor.projects.get_all_projects():
            if project.status not in {'archivé', 'clôturé', 'closed'}:
                self.project.addItem(project.name, project.id)
        index = self.project.findData(selected)
        if index >= 0:
            self.project.setCurrentIndex(index)
        self.refresh()

    def toggle_manual(self, checked):
        self.monitor.set_manual_project(self.project.currentData() if checked else None)
        self.refresh()

    def save_hours(self):
        if self.end.value() <= self.start.value():
            self.status.setText('La fin de la plage doit suivre son début.'); return
        for name, value in [('development_start_hour', self.start.value()), ('development_end_hour', self.end.value()),
                            ('development_use_habits', self.habits.isChecked())]:
            self.monitor.settings.set(name, value)
        self.refresh()

    def clear_history(self):
        try:
            if not self.monitor.clear():
                self.status.setText('Analyse en cours ; réessayez dans un instant.')
        except (OSError, ValueError) as error:
            self.status.setText(str(error))

    def refresh(self):
        monitor = self.monitor
        self.enabled.blockSignals(True); self.enabled.setChecked(monitor.enabled); self.enabled.blockSignals(False)
        self.manual.blockSignals(True); self.manual.setChecked(monitor.manual_project is not None); self.manual.blockSignals(False)
        self.manual.setText('Terminer ma session de développement' if monitor.manual_project is not None else 'Je développe')
        self.manual.setEnabled(self.project.count() > 0)
        self.project.setEnabled(monitor.manual_project is None)
        hours, learned = monitor.hours()
        ranges = ', '.join(f'{hour} h–{hour + 1} h' for hour in hours)
        text = ('Suivi actif' if monitor.enabled else 'Suivi désactivé') + f' · {monitor.activity.minutes_today()} minute(s) observée(s) aujourd’hui.'
        text += (' Horaires observés : ' if learned else ' Plage initiale réglable : ') + ranges + '.'
        text += ' Apprentissage : au moins 5 minutes dans une heure, sur 3 dates distinctes.'
        if monitor.active_project() is not None:
            text += ' Activité de développement récente : un planning adapté est disponible ci-dessous.'
        if monitor.message:
            text += ' ' + monitor.message
        self.status.setText(text)
