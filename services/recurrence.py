"""Occurrences indépendantes : les annulations restent des exceptions persistantes."""
from calendar import monthrange
from datetime import datetime, timedelta
import json
from types import SimpleNamespace


def freeze_template(task):
    fields = ('title', 'description', 'context', 'domain', 'project_id', 'kind', 'location',
              'task_type', 'priority', 'duration', 'start_date', 'end_date', 'due_date')
    return json.dumps({key: (getattr(task, key).isoformat() if isinstance(getattr(task, key), datetime)
                            else getattr(task, key)) for key in fields}, ensure_ascii=False)


def validate_task(task):
    if task.schedule_locked is not None and type(task.schedule_locked) is not bool:
        raise ValueError('Le verrouillage du créneau doit être un booléen')
    origin_start = task.start_date
    if task.recurrence_template:
        try:
            template = json.loads(task.recurrence_template)
            origin_start = datetime.fromisoformat(template['start_date'])
        except (ValueError, TypeError, KeyError):
            raise ValueError('Le modèle de répétition est invalide') from None
    if task.kind not in ('task', 'event'):
        raise ValueError('Type de tâche invalide')
    if task.recurrence not in ('none', 'daily', 'weekly', 'monthly'):
        raise ValueError('Récurrence invalide')
    if task.kind == 'event' and (not task.start_date or not task.end_date):
        raise ValueError('Un rendez-vous doit avoir un début et une fin')
    if task.start_date and task.end_date and task.end_date <= task.start_date:
        raise ValueError('La fin doit suivre le début')
    if task.recurrence != 'none' and not origin_start:
        raise ValueError('Une répétition nécessite un début planifié')
    if task.recurrence_until and origin_start and task.recurrence_until < origin_start:
        raise ValueError('La fin de répétition précède le début')


def occurrence_start(anchor, index):
    if anchor.recurrence == 'monthly':
        month = anchor.start_date.month - 1 + index
        year = anchor.start_date.year + month // 12
        month = month % 12 + 1
        return anchor.start_date.replace(year=year, month=month,
            day=min(anchor.start_date.day, monthrange(year, month)[1]))
    return anchor.start_date + timedelta(days=index * (7 if anchor.recurrence == 'weekly' else 1))


def materialize(service, horizon):
    from models import Task
    from sqlalchemy.orm import joinedload
    with service.db_service.get_session() as session:
        anchors = session.query(Task).options(joinedload(Task.subtasks)).filter(
            Task.recurrence != 'none', Task.recurrence_enabled.is_(True)).all()
        known = {(row.series_id, row.occurrence_key) for row in session.query(Task).filter(Task.series_id.is_not(None)).all()}
        for anchor in anchors:
            validate_task(anchor)
            template = json.loads(anchor.recurrence_template or freeze_template(anchor))
            for key in ('start_date', 'end_date', 'due_date'):
                if template[key]: template[key] = datetime.fromisoformat(template[key])
            origin = SimpleNamespace(**template, recurrence=anchor.recurrence)
            # Bornage explicite : une navigation lointaine ne crée pas une infinité de tâches.
            limit = min(horizon, datetime.now() + timedelta(days=366))
            for index in range(1, 3670):
                start = occurrence_start(origin, index)
                if start > limit or anchor.recurrence_until and start > anchor.recurrence_until:
                    break
                key = start.isoformat()
                series = anchor.series_id or anchor.sync_id
                if (series, key) in known:
                    continue
                shift = start - origin.start_date
                result = service.create_task(origin.title, description=origin.description,
                    context=origin.context, domain=origin.domain, project_id=origin.project_id,
                    kind=origin.kind, location=origin.location, task_type=origin.task_type,
                    priority=origin.priority, duration=origin.duration,
                    start_date=start, end_date=origin.end_date + shift if origin.end_date else None,
                    due_date=origin.due_date + shift if origin.due_date else None,
                    series_id=series, occurrence_key=key)
                if result is None:
                    raise ValueError('Une occurrence n’a pas pu être enregistrée ; vérifiez la synchronisation du projet')
                known.add((series, key))
