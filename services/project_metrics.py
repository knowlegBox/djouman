from datetime import datetime, timedelta


def project_metrics(tasks, projects, now=None):
    now = now or datetime.now()
    result = []
    for project in projects:
        group = [task for task in tasks if task.project_id == project.id and task.context == 'projects' and task.kind == 'task' and task.status != 'cancelled']
        completed = sum(task.status == 'completed' for task in group)
        result.append(dict(project=project, total=len(group), completed=completed,
            percent=round(100 * completed / len(group)) if group else None,
            in_progress=sum(task.status == 'in_progress' for task in group),
            blocked=sum(task.status == 'blocked' or task.is_blocked for task in group),
            upcoming=sum(task.status != 'completed' and task.start_date is not None and now <= task.start_date <= now + timedelta(days=7) for task in group),
            overdue=sum(task.status != 'completed' and task.due_date is not None and task.due_date < now for task in group)))
    return result
