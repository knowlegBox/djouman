"""Sélection commune aux agendas personnel et projets, sans accès réseau."""
from datetime import datetime, time, timedelta

FINISHED = {'completed', 'cancelled'}


def schedule_snapshot(task):
    return tuple(getattr(task, field, None) for field in ('start_date', 'end_date', 'duration', 'due_date',
        'status', 'kind', 'is_blocked', 'schedule_locked', 'context', 'project_id', 'task_type', 'series_id', 'recurrence', 'priority')) + (has_running_timer(task),)


def has_running_timer(task):
    return any(session.end_time is None for session in getattr(task, 'work_sessions', []))


def task_end(task):
    return task.end_date or task.start_date + timedelta(minutes=task.duration or 30)


def movable(task, now):
    return (task.kind == 'task' and task.status not in FINISHED | {'blocked', 'in_progress'}
        and not task.is_blocked and not getattr(task, 'schedule_locked', False)
        and not has_running_timer(task)
        and not getattr(task, 'series_id', None) and getattr(task, 'recurrence', 'none') == 'none'
        and (not task.start_date or task.start_date > now))


def propose_adapted(tasks, first_day, days, dev_hours, start_hour=9, end_hour=23,
                    weekends=False, now=None, recent_project=None):
    """Réserve les habitudes de code et replace les tâches flexibles, sans écriture.

    Une tâche déjà prévue sans solution garde son ancien créneau ; on recalcule
    alors les autres propositions pour ne jamais occuper cette réservation.
    """
    from .development_activity import is_development
    now = now or datetime.now()
    period_start = datetime.combine(first_day, time.min)
    period_end = period_start + timedelta(days=days)
    eligible = [task for task in tasks if movable(task, now) and
        (not task.start_date or period_start <= task.start_date < period_end)]
    eligible.sort(key=lambda task: (not is_development(task), task.due_date or datetime.max,
        -(task.priority or 1), task.project_id != recent_project, task.id))
    restored = set()
    live_start = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
    live_start += timedelta(minutes=(-live_start.minute) % 15)
    live = (live_start, live_start + timedelta(hours=1)) if recent_project is not None else None
    for _ in range(len(eligible) + 1):
        ids = {task.id for task in eligible if task.id not in restored}
        busy = [(task.start_date, task_end(task)) for task in tasks
            if task.id not in ids and task.status not in FINISHED and task.start_date]
        proposals, skipped, failed_scheduled = [], [], set()
        for task in eligible:
            if task.id in restored:
                skipped.append((task, 'Créneau actuel conservé : aucun remplacement compatible'))
                continue
            slot = None
            if not task.duration or task.duration <= 0:
                reason = 'Durée à renseigner ; créneau actuel conservé si présent'
            else:
                reason = 'Aucun créneau compatible avec les plages de développement, la durée et l’échéance'
                for offset in range(days):
                    day = first_day + timedelta(days=offset)
                    if not weekends and day.weekday() >= 5:
                        continue
                    cursor = max(datetime.combine(day, time(start_hour)), now + timedelta(minutes=1))
                    cursor = cursor.replace(second=0, microsecond=0)
                    cursor += timedelta(minutes=(-cursor.minute) % 15)
                    limit = datetime.combine(day, time(end_hour))
                    preferred = [(datetime.combine(day, time(hour)), datetime.combine(day, time(hour)) + timedelta(hours=1))
                        for hour in dev_hours]
                    # Fusionner les heures adjacentes, pour autoriser une tâche longue.
                    merged = []
                    for a, b in sorted(preferred + ([live] if live and live[0].date() == day else [])):
                        if merged and a <= merged[-1][1]:
                            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
                        else:
                            merged.append((a, b))
                    while cursor + timedelta(minutes=task.duration) <= limit:
                        end = cursor + timedelta(minutes=task.duration)
                        if task.due_date and end > task.due_date:
                            break
                        fits = (any(a <= cursor and end <= b for a, b in merged) if is_development(task)
                            else not any(cursor < b and a < end for a, b in merged))
                        protected = busy + [(datetime.combine(day, time(12)), datetime.combine(day, time(13)))]
                        if live and is_development(task) and task.project_id != recent_project:
                            protected = protected + [live]
                        if fits and not any(cursor < b and a < end for a, b in protected):
                            slot = (cursor, end)
                            break
                        cursor += timedelta(minutes=15)
                    if slot:
                        break
            if slot:
                start, end = slot
                busy.append((start, end + timedelta(minutes=10)))
                if start != task.start_date or end != task.end_date:
                    proposals.append((task, start, end))
            else:
                skipped.append((task, reason))
                if task.start_date:
                    failed_scheduled.add(task.id)
        if not failed_scheduled:
            return proposals, skipped
        restored.update(failed_scheduled)
    return [], [(task, 'Créneau conservé') for task in eligible]


def validate_schedule(tasks, proposals, expected, now=None):
    """Vérifie l'ensemble coché, y compris les anciens créneaux des lignes décochées."""
    now = now or datetime.now()
    current = {task.id: task for task in tasks}
    selected = {original.id: (start, end) for original, start, end in proposals}
    for original, start, end in proposals:
        task = current.get(original.id)
        if task is None or schedule_snapshot(task) != expected[original.id] or not movable(task, now):
            raise ValueError('Les tâches ont changé. Recalculez les propositions.')
        if start <= now or end <= start or task.due_date and end > task.due_date:
            raise ValueError('Un créneau est passé ou dépasse une échéance. Recalculez les propositions.')
    occupied = [(task.id, *(selected[task.id] if task.id in selected else (task.start_date, task_end(task))))
        for task in tasks if task.status not in FINISHED and (task.start_date or task.id in selected)]
    for index, (left_id, a, b) in enumerate(occupied):
        for right_id, c, d in occupied[index + 1:]:
            if (left_id in selected or right_id in selected) and a < d and c < b:
                raise ValueError('Les créneaux cochés chevauchent un engagement conservé. Cochez les déplacements nécessaires ou recalculez.')


def conflicts(tasks):
    scheduled = sorted((task for task in tasks if task.status not in FINISHED and task.start_date and task.end_date), key=lambda t: t.start_date)
    return [(left, right) for index, left in enumerate(scheduled) for right in scheduled[index + 1:]
            if left.start_date < right.end_date and right.start_date < left.end_date]


def propose(tasks, first_day, days, start_hour=9, end_hour=18, weekends=False, now=None):
    """Placement déterministe, sans déplacer les engagements ni déborder une échéance."""
    now = now or datetime.now()
    busy = [(task.start_date, task.end_date or task.start_date + timedelta(minutes=task.duration or 30))
            for task in tasks if task.status not in FINISHED and task.start_date]
    candidates = sorted((task for task in tasks if movable(task, now) and not task.start_date),
                        key=lambda t: (t.due_date or datetime.max, -(t.priority or 1), t.id))
    proposals, skipped = [], []
    for task in candidates:
        if not task.duration or task.duration <= 0:
            skipped.append((task, 'Durée à renseigner'))
            continue
        found = False
        for offset in range(days):
            day = first_day + timedelta(days=offset)
            if not weekends and day.weekday() >= 5:
                continue
            cursor = max(datetime.combine(day, time(start_hour)), (now + timedelta(minutes=1)).replace(second=0, microsecond=0))
            cursor += timedelta(minutes=(-cursor.minute) % 15)
            limit = datetime.combine(day, time(end_hour))
            while cursor + timedelta(minutes=task.duration) <= limit:
                end = cursor + timedelta(minutes=task.duration)
                lunch_start, lunch_end = datetime.combine(day, time(12)), datetime.combine(day, time(13))
                if task.due_date and end > task.due_date:
                    break
                overlap = next(((a, b) for a, b in busy + [(lunch_start, lunch_end)] if cursor < b and a < end), None)
                if overlap:
                    cursor = max(cursor + timedelta(minutes=15), overlap[1])
                    continue
                proposals.append((task, cursor, end))
                busy.append((cursor, end + timedelta(minutes=10)))
                found = True
                break
            if found:
                break
        if not found:
            skipped.append((task, 'Aucun créneau compatible avec la durée et l’échéance'))
    return proposals, skipped


def tasks_in_period(tasks, first_day, days=1):
    start = datetime.combine(first_day, time.min)
    stop = start + timedelta(days=days)
    result = []
    for task in tasks:
        if task.status in FINISHED:
            continue
        planned = task.start_date is not None and (
            start <= task.start_date < stop or
            task.start_date < start and task.end_date is not None and task.end_date > start)
        due = task.due_date is not None and start <= task.due_date < stop
        if planned or due:
            result.append(task)
    return sorted(result, key=lambda task: (task.start_date or task.due_date, task.id))


def overdue_tasks(tasks, now):
    return [task for task in tasks if task.status not in FINISHED and task.due_date and task.due_date < now]
