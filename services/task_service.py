"""
Service de gestion des tâches
"""
from typing import List, Optional, Dict, Any
from uuid import uuid4
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from models.task import Task
from .database import DatabaseService


class TaskService:
    """Service de gestion des tâches"""
    
    def __init__(self, db_service: DatabaseService):
        self.db_service = db_service
        self.last_sync_errors = []
        self.last_error = None
    
    def create_task(self, title: str, description: str = None, duration: int = None, 
                   priority: int = 1, status: str = 'pending', project_id: int = None, 
                   start_date: str = None, end_date: str = None,
                   task_type: str = 'feature', branch: str = None, ticket_url: str = None,
                   is_blocked: bool = False, blocked_reason: str = None,
                   effort: str = None, effort_description: str = None,
                   context: str = "projects", domain: str = None, due_date=None,
                   kind="task", location=None, recurrence="none", recurrence_until=None,
                   recurrence_enabled=True, series_id=None, occurrence_key=None, schedule_locked=False) -> Optional[Task]:
        """Crée une nouvelle tâche"""
        self.last_error = None
        session = self.db_service.get_session()
        try:
            if context not in {"personal", "projects"}:
                raise ValueError("Contexte invalide")
            task = Task(
                context=context, domain=domain, due_date=due_date,
                kind=kind, location=location, recurrence=recurrence, recurrence_until=recurrence_until,
                recurrence_enabled=recurrence_enabled, series_id=series_id, occurrence_key=occurrence_key,
                sync_id=str(uuid4()),
                title=title,
                schedule_locked=schedule_locked,
                description=description,
                duration=duration,
                priority=priority,
                status=status,
                project_id=project_id,
                start_date=start_date,
                end_date=end_date,
                task_type=task_type,
                branch=branch,
                ticket_url=ticket_url,
                is_blocked=is_blocked,
                blocked_reason=blocked_reason,
                effort=effort,
                effort_description=effort_description
            )
            from .recurrence import validate_task
            validate_task(task)
            if recurrence != 'none':
                from .recurrence import freeze_template
                task.recurrence_template = freeze_template(task)
                task.series_id = task.sync_id
                task.occurrence_key = start_date.isoformat()
            session.add(task)
            session.flush()
            from .task_sync import publish
            publish(task, session, subtasks=True)
            session.commit()
            session.refresh(task)
            return task
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            session.rollback()
            self.last_error = str(e) if isinstance(e, (ValueError, RuntimeError)) else 'Enregistrement impossible. Vérifiez le dossier du projet.'
            print(f"Erreur lors de la création de la tâche : {e}")
            return None
        finally:
            session.close()
    
    def get_task(self, task_id: int) -> Optional[Task]:
        """Récupère une tâche par son ID"""
        session = self.db_service.get_session()
        try:
            from sqlalchemy.orm import joinedload
            return session.query(Task).options(joinedload(Task.project), joinedload(Task.work_sessions), joinedload(Task.subtasks)).filter(Task.id == task_id).first()
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            print(f"Erreur lors de la récupération de la tâche : {e}")
            return None
        finally:
            session.close()
    
    def get_all_tasks(self, horizon=None) -> List[Task]:
        """Récupère toutes les tâches (après synchronisation des JSON locaux)"""
        self.sync_all_projects()
        try:
            from datetime import datetime, timedelta
            from .recurrence import materialize
            materialize(self, horizon or datetime.now() + timedelta(days=60))
        except (ValueError, OSError) as error:
            self.last_sync_errors.append(str(error))
        session = self.db_service.get_session()
        try:
            from sqlalchemy.orm import joinedload
            return session.query(Task).options(joinedload(Task.project), joinedload(Task.work_sessions), joinedload(Task.subtasks)).order_by(Task.created_at.desc()).all()
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            print(f"Erreur lors de la récupération des tâches : {e}")
            return []
        finally:
            session.close()
            
    def sync_all_projects(self):
        """Synchronise les fichiers .djouman.json vers SQLite pour tous les projets"""
        self.last_sync_errors = []
        session = self.db_service.get_session()
        try:
            from models.project import Project
            projects = session.query(Project).filter(Project.local_path != None, Project.local_path != "").all()
            for project in projects:
                try:
                    self._sync_project_tasks_internal(project, session)
                    session.commit()
                except Exception as error:
                    session.rollback()
                    self.last_sync_errors.append(str(error))
                    print(f"Erreur de synchronisation du projet : {error}")
        except Exception as e:
            session.rollback()
            self.last_sync_errors.append(str(e))
            print(f"Erreur globale de synchronisation JSON : {e}")
        finally:
            session.close()
            
    def _sync_project_tasks_internal(self, project, session):
        """Logique interne pour synchroniser un projet spécifique"""
        from .task_sync import import_project
        import_project(project, session)

    def get_tasks_by_status(self, status: str) -> List[Task]:
        """Récupère les tâches par statut"""
        session = self.db_service.get_session()
        try:
            from sqlalchemy.orm import joinedload
            return session.query(Task).options(joinedload(Task.project), joinedload(Task.work_sessions), joinedload(Task.subtasks)).filter(Task.status == status).order_by(Task.created_at.desc()).all()
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            print(f"Erreur lors de la récupération des tâches : {e}")
            return []
        finally:
            session.close()
    
    def get_tasks_by_project(self, project_id: int) -> List[Task]:
        """Récupère les tâches par projet"""
        session = self.db_service.get_session()
        try:
            from sqlalchemy.orm import joinedload
            return session.query(Task).options(joinedload(Task.project), joinedload(Task.work_sessions), joinedload(Task.subtasks)).filter(Task.project_id == project_id).order_by(Task.created_at.desc()).all()
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            print(f"Erreur lors de la récupération des tâches : {e}")
            return []
        finally:
            session.close()
    
    def update_task(self, task_id: int, **kwargs) -> bool:
        """Met à jour une tâche"""
        self.last_error = None
        session = self.db_service.get_session()
        try:
            task = session.query(Task).filter(Task.id == task_id).first()
            if not task:
                return False
            
            if kwargs.get("context", task.context) not in {"personal", "projects"}:
                raise ValueError("Contexte invalide")
            from .task_sync import FIELDS, publish, tombstone
            old_project_id = task.project_id
            source = None
            if 'project_id' in kwargs and kwargs['project_id'] != old_project_id:
                source = (task.project, task.sync_id, task.title)
                task.sync_id = str(uuid4())
                task.sync_snapshot = None
            changed = set() if kwargs else None
            for key, value in kwargs.items():
                if key in set(FIELDS.values()) | {'project_id', 'is_completed'}:
                    if getattr(task, key) != value:
                        changed.update(name for name, attr in FIELDS.items() if attr == key)
                    setattr(task, key, value)
            if 'status' in kwargs:
                task.is_completed = task.status == 'completed'
                if 'is_blocked' not in kwargs:
                    task.is_blocked = task.status == 'blocked'
            if task.project_id != old_project_id:
                session.flush()
                session.expire(task, ['project'])
                changed = None
            from .recurrence import validate_task
            validate_task(task)
            publish(task, session, fields=changed, subtasks=True)
            if source:
                # La destination doit être publiée avant de retirer la source.
                # Une erreur laisse ainsi au moins une copie récupérable.
                tombstone(*source)
            session.commit()
            return True
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            session.rollback()
            self.last_error = str(e) if isinstance(e, (ValueError, RuntimeError)) else "Enregistrement impossible. Vérifiez le dossier du projet."
            print(f"Erreur lors de la mise à jour de la tâche : {e}")
            return False
        finally:
            session.close()
    
    def apply_schedule(self, proposals, expected, now=None):
        from .schedule_commit import apply_schedule
        return apply_schedule(self, proposals, expected, now)

    def delete_task(self, task_id: int) -> bool:
        """Supprime une tâche"""
        session = self.db_service.get_session()
        try:
            task = session.query(Task).filter(Task.id == task_id).first()
            if not task:
                return False
            
            if task.series_id:
                return self.update_task(task.id, status='cancelled')
            from .task_sync import publish
            publish(task, session, deleted=True)
            session.delete(task)
            session.commit()
            return True
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            session.rollback()
            print(f"Erreur lors de la suppression de la tâche : {e}")
            return False
        finally:
            session.close()
    
    def stop_series(self, task_id):
        from datetime import datetime
        with self.db_service.get_session() as session:
            task = session.get(Task, task_id)
            if not task or not task.series_id:
                return False
            anchor = session.query(Task).filter(Task.series_id == task.series_id, Task.recurrence != 'none').first()
            if not anchor:
                return False
            anchor_id = anchor.id
            future_ids = [row.id for row in session.query(Task).filter(Task.series_id == task.series_id,
                          Task.start_date > datetime.now(), Task.status.notin_(['completed', 'cancelled'])).all()]
        if not self.update_task(anchor_id, recurrence_enabled=False):
            return False
        return all(self.update_task(identifier, status='cancelled') for identifier in future_ids)

    def mark_completed(self, task_id: int) -> bool:
        """Marque une tâche comme terminée"""
        return self.update_task(task_id, status='completed', is_completed=True)
    
    def mark_pending(self, task_id: int) -> bool:
        """Marque une tâche comme en attente"""
        return self.update_task(task_id, status='pending', is_completed=False)
    
    def search_tasks(self, query: str) -> List[Task]:
        """Recherche des tâches par titre ou description"""
        session = self.db_service.get_session()
        try:
            return session.query(Task).filter(
                Task.title.contains(query) | Task.description.contains(query)
            ).order_by(Task.created_at.desc()).all()
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            print(f"Erreur lors de la recherche : {e}")
            return []
        finally:
            session.close()
    
    def get_task_statistics(self) -> Dict[str, Any]:
        """Retourne les statistiques des tâches"""
        session = self.db_service.get_session()
        try:
            total = session.query(Task).count()
            completed = session.query(Task).filter(Task.status == 'completed').count()
            pending = session.query(Task).filter(Task.status == 'pending').count()
            in_progress = session.query(Task).filter(Task.status == 'in_progress').count()
            
            return {
                'total': total,
                'completed': completed,
                'pending': pending,
                'in_progress': in_progress,
                'completion_rate': (completed / total * 100) if total > 0 else 0
            }
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            print(f"Erreur lors du calcul des statistiques : {e}")
            return {}
        finally:
            session.close()
    
    def sync_subtasks_to_json(self, task_id: int):
        """Fusionne les modifications de sous-tâches avec le dernier document."""
        session = self.db_service.get_session()
        try:
            task = session.query(Task).filter_by(id=task_id).first()
            if not task:
                return False
            from .task_sync import publish
            publish(task, session, subtasks=True)
            session.commit()
            return True
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as error:
            session.rollback()
            print(f"Erreur de synchronisation des sous-tâches : {error}")
            return False
        finally:
            session.close()

    def create_subtask(self, task_id, title, **kwargs):
        return self._change_subtask(task_id, title=title, **kwargs)

    def update_subtask(self, subtask_id, **kwargs):
        return self._change_subtask(None, subtask_id=subtask_id, **kwargs)

    def delete_subtask(self, subtask_id):
        return self._change_subtask(None, subtask_id=subtask_id, deleted=True)

    def _change_subtask(self, task_id, subtask_id=None, deleted=False, **kwargs):
        """Publie le document avant de valider une modification de sous-tâche."""
        from models import SubTask
        from .task_sync import publish
        with self.db_service.get_session() as session:
            try:
                st = session.get(SubTask, subtask_id) if subtask_id else None
                if subtask_id and st is None:
                    return False
                task = session.get(Task, st.task_id if st else task_id)
                if task is None:
                    return False
                if deleted:
                    task.subtasks.remove(st)
                    session.delete(st)
                else:
                    if st is None:
                        st = SubTask()
                        task.subtasks.append(st)
                    for key, value in kwargs.items():
                        if key in {'title', 'is_completed', 'start_date', 'end_date', 'duration'}:
                            setattr(st, key, value)
                    if not st.title or not st.title.strip():
                        raise ValueError("Le titre d'une sous-tâche est obligatoire")
                    st.refresh_end_date()
                session.flush()
                if {'start_date', 'end_date', 'duration'} & kwargs.keys():
                    self._set_parent_dates(task)
                publish(task, session, subtasks=True)
                session.commit()
                return True
            except (SQLAlchemyError, OSError, ValueError, RuntimeError) as error:
                session.rollback()
                print(f"Erreur de modification de sous-tâche : {error}")
                return False

    @staticmethod
    def _set_parent_dates(task):
        starts = [st.start_date for st in task.subtasks if st.start_date]
        ends = [st.end_date for st in task.subtasks if st.end_date]
        if starts:
            task.start_date = min(starts)
        if ends:
            task.end_date = max(ends)
        if task.start_date and task.end_date:
            task.duration = int((task.end_date - task.start_date).total_seconds() / 60)

    def update_parent_task_dates(self, task_id: int):
        """Met à jour les dates de la tâche parente en fonction de ses sous-tâches"""
        session = self.db_service.get_session()
        try:
            from models.subtask import SubTask
            task = session.query(Task).filter(Task.id == task_id).first()
            if not task: return
            
            subtasks = session.query(SubTask).filter(SubTask.task_id == task_id).all()
            if not subtasks: return

            for st in subtasks:
                if st.start_date is not None and st.duration is not None and st.end_date is None:
                    st.refresh_end_date()
                elif st.start_date is not None and st.end_date is not None and st.duration is None:
                    st.refresh_duration_from_dates()
            
            starts = [st.start_date for st in subtasks if st.start_date]
            ends = [st.end_date for st in subtasks if st.end_date]
            
            if starts:
                task.start_date = min(starts)
            if ends:
                task.end_date = max(ends)
            
            if task.start_date and task.end_date:
                diff = task.end_date - task.start_date
                task.duration = int(diff.total_seconds() / 60)
                
            from .task_sync import publish
            publish(task, session, subtasks=True)
            session.commit()
            
        except (SQLAlchemyError, OSError, ValueError, RuntimeError) as e:
            session.rollback()
            print(f"Erreur update_parent_task_dates : {e}")
        finally:
            session.close()
