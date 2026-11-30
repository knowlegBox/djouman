"""Échanges idempotents entre SQLite et le document de chaque projet.

Le JSON est publié avant le commit SQLite : après une interruption, son prochain
import rétablit la base. Les suppressions sont conservées dans le document.
"""
import json
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

from models import Task, SubTask
from .json_storage import JsonStorageService


FIELDS = {
    "kind": "kind", "location": "location", "recurrence": "recurrence",
    "recurrence_until": "recurrence_until", "recurrence_enabled": "recurrence_enabled",
    "series_id": "series_id", "occurrence_key": "occurrence_key",
    "recurrence_template": "recurrence_template",
    "context": "context", "domain": "domain", "due_date": "due_date",
    "title": "title", "description": "description", "status": "status",
    "priority": "priority", "type": "task_type", "duration": "duration",
    "start_date": "start_date", "end_date": "end_date", "branch": "branch",
    "schedule_locked": "schedule_locked",
    "ticket_url": "ticket_url", "is_blocked": "is_blocked",
    "blocked_reason": "blocked_reason", "effort": "effort",
    "effort_description": "effort_description", "in_sprint": "in_sprint",
}
STATUSES = {"todo": "pending", "done": "completed", "in progress": "in_progress"}
VALID_STATUSES = {"pending", "in_progress", "completed", "blocked", "cancelled"}


def nodes(data):
    """Parcourt les deux formats sans perdre les métadonnées des épopées."""
    for key in ("tasks", "epics"):
        if not isinstance(data.get(key, []), list):
            raise ValueError(f"{key} doit être une liste")
        for node in data.get(key, []):
            if not isinstance(node, dict):
                raise ValueError("Chaque tâche ou épopée doit être un objet")
            if "tasks" in node:
                yield from nodes({"tasks": node["tasks"]})
            elif node.get("title") or node.get("name"):
                yield node


def identity(node):
    value = node.get("id")
    if value is None:
        value = str(uuid4())
    else:
        # Les anciens identifiants non UUID sont remplacés au premier import.
        try:
            value = str(UUID(str(value)))
        except ValueError:
            value = str(uuid4())
    node["id"] = value
    return value


def date(value):
    if not value:
        return None
    result = datetime.fromisoformat(value) if isinstance(value, str) else value
    if result.tzinfo is not None:
        # Les horaires de planification sont affichés dans l'heure locale.
        result = result.astimezone().replace(tzinfo=None)
    return result


def duration(value):
    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
        raise ValueError("La durée doit être un entier positif ou nul")
    return value


def serialize(task):
    result = {key: getattr(task, attr) for key, attr in FIELDS.items()}
    result.update(id=task.sync_id, priority=task.priority_text.lower())
    for key in ("start_date", "end_date", "due_date", "recurrence_until"):
        result[key] = result[key].isoformat() if result[key] else None
    result["subtasks"] = []
    for st in sorted(task.subtasks, key=lambda item: item.id or 0):
        if not st.sync_id:
            st.sync_id = str(uuid4())
        result["subtasks"].append({
            "id": st.sync_id, "title": st.title,
            "status": "completed" if st.is_completed else "pending",
            "duration": st.duration,
            "start_date": st.start_date.isoformat() if st.start_date else None,
            "end_date": st.end_date.isoformat() if st.end_date else None,
        })
    return result


def apply_node(task, node, session):
    task.context = node.get('context', task.context or 'projects')
    task.kind = node.get('kind', task.kind or 'task')
    task.recurrence = node.get('recurrence', task.recurrence or 'none')
    task.title = node.get("title") or node.get("name")
    if not isinstance(task.title, str) or not task.title.strip():
        raise ValueError("Le titre d'une tâche est obligatoire")
    for key, attr in FIELDS.items():
        if key in node and key not in ("title", "priority", "status", "start_date", "end_date", "due_date", "recurrence_until", "duration"):
            setattr(task, attr, node[key])
    priority = node.get("priority", "moyen")
    task.priority = {"faible": 1, "moyen": 2, "élevé": 3}.get(str(priority).lower(), priority)
    if task.priority not in (1, 2, 3):
        raise ValueError("Priorité invalide")
    task.status = STATUSES.get(node.get("status", "pending"), node.get("status", "pending"))
    if task.status not in VALID_STATUSES:
        raise ValueError("Statut invalide")
    task.is_completed = task.status == "completed"
    task.is_blocked = task.status == "blocked" or bool(node.get("is_blocked", False))
    if task.context not in ('personal', 'projects'):
        raise ValueError("Contexte de tâche invalide")
    for key in ("start_date", "end_date", "due_date", "recurrence_until"):
        if key in node:
            setattr(task, key, date(node[key]))
    if "duration" in node:
        task.duration = duration(node["duration"])
    from .recurrence import validate_task
    validate_task(task)
    existing = {st.sync_id: st for st in task.subtasks if st.sync_id}
    legacy = [st for st in task.subtasks if not st.sync_id]
    seen = set()
    if not isinstance(node.get("subtasks", []), list):
        raise ValueError("subtasks doit être une liste")
    for index, raw in enumerate(node.get("subtasks", [])):
        st_node = {"title": raw} if isinstance(raw, str) else raw
        if not isinstance(st_node, dict):
            raise ValueError("Chaque sous-tâche doit être un objet ou un titre")
        node["subtasks"][index] = st_node
        st_id = identity(st_node)
        if st_id in seen:
            raise ValueError("Identifiant de sous-tâche dupliqué")
        seen.add(st_id)
        st = existing.get(st_id)
        if st is None:
            st = next((item for item in legacy if item.title == st_node.get("title")), None)
            if st:
                legacy.remove(st)
        if st_node.get("deleted"):
            if st:
                session.delete(st)
                task.subtasks.remove(st)
            continue
        if st is None:
            st = SubTask(sync_id=st_id, title=st_node.get("title") or st_node.get("name"))
            task.subtasks.append(st)
        st.sync_id = st_id
        st.title = st_node.get("title") or st_node.get("name")
        if not isinstance(st.title, str) or not st.title.strip():
            raise ValueError("Le titre d'une sous-tâche est obligatoire")
        st.is_completed = st_node.get("status", "pending") in ("done", "completed")
        for key in ("start_date", "end_date"):
            if key in st_node:
                setattr(st, key, date(st_node[key]))
        if "duration" in st_node:
            st.duration = duration(st_node["duration"])
        st.refresh_end_date()
    session.flush()
    task.sync_snapshot = json.dumps(serialize(task), ensure_ascii=False)


def import_project(project, session):
    if not Path(project.local_path).is_dir():
        return
    storage = JsonStorageService(project.local_path)
    with storage.transaction() as data:
        tasks = session.query(Task).filter_by(project_id=project.id).all()
        by_id = {task.sync_id: task for task in tasks if task.sync_id}
        legacy = [task for task in tasks if not task.sync_id]
        seen = set()
        for node in nodes(data):
            uid = identity(node)
            if uid in seen:
                raise ValueError("Identifiant de tâche dupliqué")
            seen.add(uid)
            task = by_id.get(uid)
            if task is None:
                task = next((item for item in legacy if item.title == (node.get("title") or node.get("name"))), None)
                if task:
                    legacy.remove(task)
            if node.get("deleted"):
                if task:
                    session.delete(task)
                continue
            if task is None:
                task = Task(project_id=project.id, sync_id=uid)
                session.add(task)
            task.sync_id = uid
            apply_node(task, node, session)


def tombstone(project, uid, title):
    if not project or not project.local_path:
        return
    if not Path(project.local_path).is_dir():
        raise OSError("Le dossier du projet est inaccessible")
    with JsonStorageService(project.local_path).transaction() as data:
        node = next((item for item in nodes(data)
                     if (item.get("id") == uid if uid else (item.get("title") or item.get("name")) == title)), None)
        if node is None:
            node = {"id": uid or str(uuid4()), "title": title}
            data.setdefault("tasks", []).append(node)
        node["deleted"] = True


def publish(task, session, *, deleted=False, subtasks=False, fields=None):
    """Fusionne seulement les champs modifiés avec la dernière version JSON."""
    project = task.project
    if deleted:
        tombstone(project, task.sync_id, task.title)
        return
    if not project or not project.local_path:
        return
    if not Path(project.local_path).is_dir():
        raise OSError("Le dossier du projet est inaccessible")
    storage = JsonStorageService(project.local_path)
    current = serialize(task)
    baseline = json.loads(task.sync_snapshot) if task.sync_snapshot else {}
    with storage.transaction() as data:
        candidates = list(nodes(data))
        ids = [str(item['id']) for item in candidates if item.get('id') is not None]
        if len(ids) != len(set(ids)):
            raise ValueError("Identifiant de tâche dupliqué dans le document")
        node = next((item for item in candidates if item.get("id") == task.sync_id), None) if task.sync_id else None
        if node is None and not task.sync_id:
            node = next((item for item in candidates if (item.get("title") or item.get("name")) == task.title), None)
        if node is None:
            node = current.copy()
            data.setdefault("tasks", []).append(node)
        if node.get("deleted"):
            raise ValueError("Cette tâche a été supprimée dans le fichier JSON")
        task.sync_id = identity(node)
        for key in FIELDS:
            if (fields is None or key in fields) and (not baseline or current[key] != baseline.get(key)):
                node[key] = current[key]
        if subtasks:
            remote = node.setdefault("subtasks", [])
            if not isinstance(remote, list) or any(not isinstance(item, (str, dict)) for item in remote):
                raise ValueError("subtasks doit être une liste de titres ou d'objets")
            # Les chaînes de l'ancien format seront normalisées à l'import.
            remote[:] = [{"title": item} if isinstance(item, str) else item for item in remote]
            before = {item["id"]: item for item in baseline.get("subtasks", [])}
            after = {item["id"]: item for item in current["subtasks"]}
            for uid, item in after.items():
                target = next((entry for entry in remote if entry.get("id") == uid), None)
                if target is None:
                    remote.append(item)
                else:
                    for key, value in item.items():
                        if value != before.get(uid, {}).get(key):
                            target[key] = value
            for uid in before.keys() - after.keys():
                target = next((entry for entry in remote if entry.get("id") == uid), None)
                if target:
                    target["deleted"] = True
        apply_node(task, node, session)
