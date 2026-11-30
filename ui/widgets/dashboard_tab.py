from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QGridLayout, QTableWidget, QTableWidgetItem, QHeaderView, QDialog
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont

class StatCard(QFrame):
    def __init__(self, title, value, color="#3498db"):
        super().__init__()
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet(f"""
            QFrame {{
                background-color: #1a211d;
                border: 1px solid #3c4a42;
                border-radius: 8px;
            }}
        """)
        
        layout = QVBoxLayout(self)
        
        title_label = QLabel(title)
        title_label.setStyleSheet("color: #888; font-size: 14px;")
        layout.addWidget(title_label)
        
        value_label = QLabel(str(value))
        value_label.setStyleSheet(f"color: {color}; font-size: 28px; font-weight: bold;")
        value_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(value_label)
        
        layout.addStretch()

class DashboardTab(QWidget):
    task_requested = Signal(object)
    """Onglet affichant le tableau de bord et les statistiques de temps"""
    
    def __init__(self, task_service, project_service, work_session_service):
        super().__init__()
        self.task_service = task_service
        self.project_service = project_service
        self.work_session_service = work_session_service
        self.setup_ui()
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        
        # Titre
        title = QLabel("📊 Tableau de Bord")
        title.setFont(QFont("Inter", 24, QFont.Bold))
        layout.addWidget(title)
        
        layout.addSpacing(20)
        
        # Grille de stats
        self.stats_layout = QGridLayout()
        layout.addLayout(self.stats_layout)
        note = QLabel('Avancement = tâches déclarées terminées / tâches non annulées. Les rendez-vous et sous-tâches ne sont pas comptés. Double-cliquez un indicateur pour voir les tâches.')
        note.setWordWrap(True); layout.addWidget(note)
        self.projects_table = QTableWidget(0, 8)
        self.projects_table.setHorizontalHeaderLabels(['Projet', 'État', 'Avancement', 'Terminées', 'En cours', 'Bloquées', 'À venir (7 j)', 'En retard'])
        self.projects_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.projects_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.projects_table.cellDoubleClicked.connect(self.open_metric)
        layout.addWidget(self.projects_table)
        
        layout.addStretch()
        
    def refresh_data(self):
        """Met à jour les statistiques"""
        # Nettoyer l'ancien layout
        for i in reversed(range(self.stats_layout.count())): 
            self.stats_layout.itemAt(i).widget().setParent(None)
            
        tasks = [task for task in self.task_service.get_all_tasks() if task.context == "projects"]
        projects = self.project_service.get_all_projects()
        from services.project_metrics import project_metrics
        self.metric_rows = project_metrics(tasks, projects)
        self.projects_table.setRowCount(len(self.metric_rows))
        for row, metric in enumerate(self.metric_rows):
            values = [metric['project'].name, metric['project'].status,
                      f"{metric['percent']} % ({metric['completed']}/{metric['total']})" if metric['percent'] is not None else 'Non évalué',
                      metric['completed'], metric['in_progress'], metric['blocked'], metric['upcoming'], metric['overdue']]
            for column, value in enumerate(values):
                self.projects_table.setItem(row, column, QTableWidgetItem(str(value)))
        
        total_tasks = len(tasks)
        completed = sum(1 for t in tasks if t.status == 'completed')
        in_progress = sum(1 for t in tasks if t.status == 'in_progress')
        
        total_time_sec = 0
        for p in projects:
            total_time_sec += self.work_session_service.get_project_total_time(p.id)
            
        hours = total_time_sec // 3600
        mins = (total_time_sec % 3600) // 60
        time_str = f"{hours}h {mins}m"
        
        self.stats_layout.addWidget(StatCard("Tâches totales", total_tasks, "#ffffff"), 0, 0)
        self.stats_layout.addWidget(StatCard("Tâches terminées", completed, "#4edea3"), 0, 1)
        self.stats_layout.addWidget(StatCard("Tâches en cours", in_progress, "#3498db"), 0, 2)
        self.stats_layout.addWidget(StatCard("Temps total travaillé", time_str, "#f39c12"), 0, 3)

    def open_metric(self, row, column):
        from datetime import datetime, timedelta
        now = datetime.now()
        metric = self.metric_rows[row]
        tasks = [task for task in self.task_service.get_all_tasks() if task.project_id == metric['project'].id
                 and task.context == 'projects' and task.kind == 'task' and task.status != 'cancelled']
        predicates = {3: lambda t: t.status == 'completed', 4: lambda t: t.status == 'in_progress',
            5: lambda t: t.status == 'blocked' or t.is_blocked,
            6: lambda t: t.status != 'completed' and t.start_date and now <= t.start_date <= now + timedelta(days=7),
            7: lambda t: t.status != 'completed' and t.due_date and t.due_date < now}
        if column in predicates: tasks = [task for task in tasks if predicates[column](task)]
        dialog = QDialog(self); dialog.setWindowTitle(metric['project'].name); dialog.resize(650, 400)
        layout = QVBoxLayout(dialog); table = QTableWidget(len(tasks), 2)
        table.setHorizontalHeaderLabels(['Tâche', 'Statut']); table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        for index, task in enumerate(tasks):
            table.setItem(index, 0, QTableWidgetItem(task.title)); table.setItem(index, 1, QTableWidgetItem(task.status_text))
        def open_task(index, _):
            dialog.accept(); self.task_requested.emit(tasks[index])
        table.cellDoubleClicked.connect(open_task); layout.addWidget(table); dialog.exec()
