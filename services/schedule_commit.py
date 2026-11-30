"""Validation groupée des déplacements et publication des dates sous verrou."""
from contextlib import ExitStack
from pathlib import Path
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload
from models import Task
from .json_storage import JsonStorageService
from .planning import schedule_snapshot, validate_schedule
from .task_sync import nodes, apply_node


def apply_schedule(service, proposals, expected, now=None):
    service.last_error = None
    if not proposals:
        return True
    service.get_all_tasks()
    if service.last_sync_errors:
        service.last_error = 'Synchronisation à corriger avant de planifier.'
        return False
    session = service.db_service.get_session()
    backups = []
    try:
        tasks = session.query(Task).options(joinedload(Task.project), joinedload(Task.subtasks), joinedload(Task.work_sessions)).all()
        current = {task.id: task for task in tasks}
        validate_schedule(tasks, proposals, expected, now)
        paths = {str(Path(current[original.id].project.local_path).resolve()) for original, _, _ in proposals
            if current[original.id].project and current[original.id].project.local_path}
        with ExitStack() as locks:
            documents = {}
            for path in sorted(paths):
                if not Path(path).is_dir():
                    raise OSError('Dossier du projet inaccessible')
                storage = JsonStorageService(path)
                document = locks.enter_context(storage.transaction())
                documents[path] = document
            targets = {}
            # Relire les métadonnées sous les verrous avant de préparer les écritures.
            for original, _, _ in proposals:
                task = current[original.id]
                if not task.project or not task.project.local_path:
                    continue
                path = str(Path(task.project.local_path).resolve())
                candidates = list(nodes(documents[path]))
                matches = [node for node in candidates if node.get('id') == task.sync_id and not node.get('deleted')]
                if len(matches) != 1:
                    raise ValueError('Une tâche a été supprimée ou dupliquée dans le projet. Recalculez.')
                node = matches[0]
                apply_node(task, node, session)
                if schedule_snapshot(task) != expected[original.id]:
                    raise ValueError('Le planning a changé dans un projet. Recalculez les propositions.')
                targets[task.id] = (path, node)
            validate_schedule(tasks, proposals, expected, now)
            for original, start, end in proposals:
                task = current[original.id]
                if task.id in targets:
                    path, node = targets[task.id]
                    previous = (node.get('start_date'), node.get('end_date'))
                    following = (start.isoformat(), end.isoformat())
                    backups.append((path, task.sync_id, previous, following))
                    node['start_date'], node['end_date'] = following
                    apply_node(task, node, session)
                else:
                    task.start_date, task.end_date = start, end
            session.flush()
        session.commit()
        return True
    except (SQLAlchemyError, OSError, ValueError, RuntimeError) as error:
        session.rollback()
        rollback_failed = False
        # Si une publication échoue après celle d'un autre projet, restituer les
        # anciennes dates sans écraser les autres champs ni une édition plus récente.
        for path in sorted({item[0] for item in backups}):
            try:
                with JsonStorageService(path).transaction() as document:
                    for node in nodes(document):
                        backup = next((item for item in backups if item[0] == path and item[1] == node.get('id')), None)
                        if backup and not node.get('deleted') and (node.get('start_date'), node.get('end_date')) == backup[3]:
                            node['start_date'], node['end_date'] = backup[2]
            except (OSError, ValueError, RuntimeError):
                rollback_failed = True
        service.last_error = ('Enregistrement interrompu. Vérifiez les fichiers des projets puis recalculez le planning.'
            if rollback_failed else (str(error) if isinstance(error, (ValueError, RuntimeError)) else
                'Enregistrement impossible ; les anciens créneaux ont été conservés.'))
        return False
    finally:
        session.close()
