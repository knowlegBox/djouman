from utils.clock import utc_now
"""
Modèle de tâche pour l'application Todo List
"""
from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, Boolean, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime
from .base import Base


class Task(Base):
    """Modèle pour les tâches"""
    __tablename__ = 'tasks'
    __table_args__ = (UniqueConstraint('project_id', 'sync_id'), UniqueConstraint('series_id', 'occurrence_key'))
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    sync_id = Column(String(36), nullable=True)
    sync_snapshot = Column(Text, nullable=True)
    title = Column(String(255), nullable=False)
    context = Column(String(20), default='projects', nullable=False)
    domain = Column(String(100), nullable=True)
    due_date = Column(DateTime, nullable=True)
    kind = Column(String(20), default='task', nullable=False)
    location = Column(String(255), nullable=True)
    recurrence = Column(String(20), default='none', nullable=False)
    recurrence_until = Column(DateTime, nullable=True)
    recurrence_enabled = Column(Boolean, default=True)
    recurrence_template = Column(Text, nullable=True)
    series_id = Column(String(36), nullable=True)
    occurrence_key = Column(String(32), nullable=True)
    description = Column(Text)
    duration = Column(Integer)  # Durée en minutes
    priority = Column(Integer, default=1)  # 1=Faible, 2=Moyen, 3=Élevé
    status = Column(String(20), default='pending')  # pending, in_progress, completed, cancelled
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    schedule_locked = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)
    task_type = Column(String(50), default='feature') # bug, feature, refactor, test, doc, hotfix
    branch = Column(String(100))
    ticket_url = Column(String(255))
    is_blocked = Column(Boolean, default=False)
    blocked_reason = Column(Text)
    effort = Column(String(50))
    effort_description = Column(Text)
    
    project_id = Column(Integer, ForeignKey('projects.id'))
    is_completed = Column(Boolean, default=False)
    in_sprint = Column(Boolean, default=False)
    
    # Relations
    project = relationship("Project", back_populates="tasks", lazy="select")
    work_sessions = relationship("WorkSession", back_populates="task", cascade="all, delete-orphan")
    subtasks = relationship("SubTask", back_populates="task", cascade="all, delete-orphan", order_by="SubTask.id")
    
    def __repr__(self):
        return f"<Task(id={self.id}, title='{self.title}', status='{self.status}')>"
    
    @property
    def priority_text(self):
        """Retourne le texte de priorité"""
        priority_map = {1: "Faible", 2: "Moyen", 3: "Élevé"}
        return priority_map.get(self.priority, "Inconnu")
    
    @property
    def status_text(self):
        """Retourne le texte de statut"""
        status_map = {
            'blocked': "Bloquée",
            'pending': "En attente",
            'in_progress': "En cours",
            'completed': "Terminée",
            'cancelled': "Annulée"
        }
        return status_map.get(self.status, "Inconnu")
    
    @property
    def duration_text(self):
        """Retourne la durée formatée"""
        if not self.duration:
            return "Non définie"
        
        hours = self.duration // 60
        minutes = self.duration % 60
        
        if hours > 0:
            return f"{hours}h {minutes}min" if minutes > 0 else f"{hours}h"
        else:
            return f"{minutes}min"
