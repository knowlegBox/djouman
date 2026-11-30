"""
Service de configuration de la base de données
"""
from sqlalchemy import Column, create_engine, inspect, text
from sqlalchemy.schema import CreateColumn
import sqlite3
from pathlib import Path
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
from models import Base, Task, Project  # Import des modèles pour enregistrement
from config.settings import DATABASE_URL

# Création du moteur SQLAlchemy
engine = create_engine(
    DATABASE_URL,
    poolclass=StaticPool,
    connect_args={
        "check_same_thread": False  # Nécessaire pour SQLite avec plusieurs threads
    },
    echo=False  # Mettre à True pour voir les requêtes SQL
)

# Création de la session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class DatabaseService:
    """Service de gestion de la base de données"""
    
    def __init__(self, db_engine=None):
        self.engine = db_engine if db_engine is not None else engine
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False) if db_engine is not None else SessionLocal
    
    def get_session(self) -> Session:
        """Retourne une nouvelle session de base de données"""
        return self.SessionLocal()
    
    def create_tables(self):
        """Crée toutes les tables dans la base de données"""
        self._migrate_columns()
        Base.metadata.create_all(bind=self.engine)
        with self.engine.begin() as connection:
            connection.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_task_occurrence ON tasks (series_id, occurrence_key) WHERE series_id IS NOT NULL AND occurrence_key IS NOT NULL'))

    def _migrate_columns(self):
        """Migration additive des anciennes installations, avec sauvegarde SQLite.

        Aucun renommage ou retrait de colonne n'est effectué automatiquement.
        """
        missing = []
        inspector = inspect(self.engine)
        table_names = set(inspector.get_table_names())
        if 'schema_version' in table_names:
            with self.engine.connect() as connection:
                version = connection.execute(text('SELECT MAX(version) FROM schema_version')).scalar()
            if version is not None and version > 4:
                raise ValueError("Cette base nécessite une version plus récente de Djouman")
        for table in Base.metadata.sorted_tables:
            if table.name not in table_names:
                continue
            existing = {column['name'] for column in inspector.get_columns(table.name)}
            missing.extend((table, column) for column in table.columns if column.name not in existing)
        if missing and self.engine.url.database not in (None, '', ':memory:'):
            source = Path(self.engine.url.database)
            from datetime import datetime
            backup = source.with_name(source.name + '.' + datetime.now().strftime('%Y%m%d%H%M%S%f') + '.bak')
            with sqlite3.connect(source) as src, sqlite3.connect(backup) as dst:
                src.backup(dst)
        with self.engine.begin() as connection:
            for table, column in missing:
                # Appliquer les valeurs par défaut scalaires aux anciennes lignes.
                definition = Column(column.name, column.type, nullable=True)
                compiled = str(CreateColumn(definition).compile(dialect=self.engine.dialect))
                connection.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {compiled}'))
                if column.default is not None and column.default.is_scalar:
                    connection.execute(text(f'UPDATE "{table.name}" SET "{column.name}" = :value'),
                                       {"value": column.default.arg})
            connection.execute(text('CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)'))
            connection.execute(text('DELETE FROM schema_version'))
            connection.execute(text('INSERT INTO schema_version (version) VALUES (4)'))
    
    def drop_tables(self):
        """Supprime toutes les tables de la base de données"""
        Base.metadata.drop_all(bind=self.engine)
    
    def close(self):
        """Ferme la connexion à la base de données"""
        self.engine.dispose()
