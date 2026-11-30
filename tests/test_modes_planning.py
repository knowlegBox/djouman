from datetime import date, datetime
from services.task_service import TaskService
from services.planning import tasks_in_period, overdue_tasks
from services.json_storage import JsonStorageService


def test_personal_task_round_trip_and_context_change(db):
    service = TaskService(db)
    task = service.create_task('Pharmacie', context='personal', domain='Santé',
                               due_date=datetime(2026, 11, 25, 18))
    assert task is not None
    assert service.get_task(task.id).domain == 'Santé'
    assert service.update_task(task.id, context='projects')
    again = service.get_task(task.id)
    assert again.context == 'projects'
    assert again.due_date == datetime(2026, 11, 25, 18)
    assert not service.update_task(task.id, context='unknown')
    assert service.get_task(task.id).context == 'projects'


def test_context_move_detaches_json_source_without_resurrection(db, project):
    service = TaskService(db)
    task = service.create_task('Démarche', project_id=project.id)
    assert service.update_task(task.id, context='personal', domain='Administratif', project_id=None)
    tasks = service.get_all_tasks()
    assert len(tasks) == 1 and tasks[0].context == 'personal'
    assert JsonStorageService(project.local_path).get_tasks()[0]['deleted']


def test_json_preserves_context_domain_and_independent_due_date(db, project):
    service = TaskService(db)
    task = service.create_task('Préparer', project_id=project.id, domain='Travail',
                               due_date=datetime(2026, 11, 28, 17))
    assert service.update_task(task.id, start_date=datetime(2026, 11, 24, 9))
    reloaded = service.get_all_tasks()[0]
    assert reloaded.due_date == datetime(2026, 11, 28, 17)
    assert reloaded.domain == 'Travail'


def test_agenda_combines_modes_and_separates_due_from_planned(db):
    service = TaskService(db)
    personal = service.create_task('Santé', context='personal', due_date=datetime(2026, 11, 23, 18))
    work = service.create_task('Livraison', start_date=datetime(2026, 11, 23, 10), end_date=datetime(2026, 11, 23, 11))
    spanning = service.create_task('Longue', start_date=datetime(2026, 11, 22, 23), end_date=datetime(2026, 11, 23, 1))
    service.create_task('Ancienne', start_date=datetime(2026, 11, 22, 10), end_date=datetime(2026, 11, 22, 11))
    service.create_task('Terminée', status='completed', due_date=datetime(2026, 11, 23, 10))
    service.create_task('Sans date', context='personal')
    tasks = service.get_all_tasks()
    assert {task.id for task in tasks_in_period(tasks, date(2026, 11, 23))} == {personal.id, work.id, spanning.id}
    assert {task.id for task in overdue_tasks(tasks, datetime(2026, 11, 24))} == {personal.id}


def test_mode_ui_filters_tasks_and_preserves_shared_agenda(qapp):
    from services import DatabaseService
    from ui.main_window import MainWindow
    DatabaseService().create_tables()
    window = MainWindow()
    service = window.task_service
    personal = service.create_task('Personnel test', context='personal', domain='Santé', start_date=datetime.now())
    work = service.create_task('Projet test', start_date=datetime.now())
    try:
        window.load_data()
        window.mode_combo.setCurrentIndex(window.mode_combo.findData('personal'))
        assert window.task_model.rowCount() == 1
        window.show_planner(1)
        assert window.planner_tab.table.rowCount() == 2
        window.planner_tab.scope.setCurrentIndex(window.planner_tab.scope.findData('personal'))
        assert window.planner_tab.table.rowCount() == 1
        window.mode_combo.setCurrentIndex(window.mode_combo.findData('projects'))
        assert window.task_model.rowCount() == 1
        assert window.settings_service.get('active_mode') == 'projects'
    finally:
        service.delete_task(personal.id)
        service.delete_task(work.id)
        window.close()


def test_personal_dialog_hides_dev_fields_and_saves(qapp, db):
    from services import ProjectService
    from ui.task_dialog import TaskDialog
    service = TaskService(db)
    dialog = TaskDialog(service, ProjectService(db), default_context='personal')
    dialog.title_input.setText('Sport')
    dialog.domain_combo.setCurrentText('Santé')
    assert dialog.type_combo.isHidden()
    assert not dialog.domain_combo.isHidden()
    dialog.save_task()
    task = service.get_all_tasks()[0]
    assert task.context == 'personal' and task.domain == 'Santé'
    assert task.project_id is None
