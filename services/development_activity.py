"""Indices locaux d'activité : métadonnées de fichiers et minutes confirmées.

Aucun contenu source, nom de fichier, frappe clavier ou appel réseau n'est conservé.
Les modifications ne prouvent pas une présence humaine et ne lancent pas le minuteur.
"""
import json
import os
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from config.settings import DATA_DIR
from utils.atomic_json import atomic_write_json


CODE_SUFFIXES = {'.py', '.pyw', '.js', '.jsx', '.ts', '.tsx', '.vue', '.svelte', '.html', '.css',
    '.scss', '.sass', '.less', '.go', '.rs', '.java', '.kt', '.kts', '.cs', '.fs', '.vb', '.php',
    '.rb', '.c', '.h', '.cpp', '.hpp', '.swift', '.m', '.mm', '.dart', '.sql', '.sh', '.ps1',
    '.bat', '.yaml', '.yml', '.toml', '.json', '.xml', '.ex', '.exs', '.erl', '.clj', '.r', '.lua'}
IGNORED_DIRS = {'node_modules', 'venv', 'env', '__pycache__', 'build', 'dist', 'target', 'vendor',
    'coverage', 'bin', 'obj', 'site-packages', 'installer_output', 'output'}
IGNORED_FILES = {'package-lock.json', 'composer.lock', 'pnpm-lock.yaml'}


def is_development(task):
    return task.context == 'projects' and task.task_type in {'feature', 'bug', 'refactor', 'test', 'hotfix'}


class ProjectCodeScanner:
    def __init__(self, max_entries=50000):
        self.snapshots = {}
        self.max_entries = max_entries

    def reset(self):
        self.snapshots.clear()

    def scan(self, projects):
        """Première lecture = référence. Les lectures incomplètes ne créent pas d'activité."""
        roots = {os.path.normcase(os.path.abspath(path)) for _, path in projects}
        changes, warnings = {}, []
        active = set()
        for project_id, path in projects:
            root = os.path.normcase(os.path.abspath(path))
            key = (project_id, root)
            active.add(key)
            snapshot, count = {}, 0
            try:
                if not Path(root).is_dir():
                    raise OSError()
                stack = [root]
                while stack:
                    with os.scandir(stack.pop()) as entries:
                        for entry in entries:
                            count += 1
                            if count > self.max_entries:
                                raise ValueError('Dossier trop volumineux pour le suivi')
                            if entry.is_symlink():
                                continue
                            stat = entry.stat(follow_symlinks=False)
                            if getattr(stat, 'st_file_attributes', 0) & 0x400:  # Jonctions Windows.
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                if (not entry.name.startswith('.') and entry.name.lower() not in IGNORED_DIRS
                                        and os.path.normcase(entry.path) not in roots):
                                    stack.append(entry.path)
                            elif (not entry.name.startswith('.') and entry.name not in IGNORED_FILES
                                    and Path(entry.name).suffix.lower() in CODE_SUFFIXES
                                    and not entry.name.endswith(('.min.js', '.min.css', '.generated.cs'))):
                                snapshot[entry.path] = (stat.st_mtime_ns, stat.st_size)
                previous = self.snapshots.get(key)
                self.snapshots[key] = snapshot
                if previous is not None:
                    changed = sum(previous.get(name) != snapshot.get(name) for name in previous.keys() | snapshot.keys())
                    if changed:
                        changes[project_id] = changed
            except (OSError, ValueError):
                warnings.append(f'Projet {project_id} : dossier inaccessible, incomplet ou trop volumineux ; suivi suspendu.')
                self.snapshots.pop(key, None)
        self.snapshots = {key: value for key, value in self.snapshots.items() if key in active}
        return changes, warnings


class DevelopmentActivity:
    """Une observation par minute, projet et source, conservée 60 jours."""
    def __init__(self, path=None):
        self.path = Path(path) if path else DATA_DIR / 'development_activity.json'
        self.samples = {}
        self.error = None
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding='utf-8'))
                for sample in data['samples']:
                    stamp = datetime.fromisoformat(sample['minute'])
                    if (stamp.tzinfo is not None or type(sample['project_id']) is not int
                            or sample['source'] not in {'files', 'manual', 'timer'}):
                        raise ValueError()
                    self.samples[(stamp.replace(second=0, microsecond=0), sample['project_id'], sample['source'])] = True
                if self.prune():
                    self.save()
        except (OSError, ValueError, TypeError, KeyError):
            self.samples = {}
            self.error = 'Historique de développement illisible. Effacez-le depuis le panneau de suivi pour recommencer.'

    def record(self, project_id, source, now=None):
        if self.error:
            raise ValueError(self.error)
        if type(project_id) is not int or source not in {'files', 'manual', 'timer'}:
            raise ValueError('Observation de développement invalide')
        now = now or datetime.now()
        self.prune(now)
        self.samples[(now.replace(second=0, microsecond=0), project_id, source)] = True

    def prune(self, now=None):
        now = now or datetime.now()
        before = len(self.samples)
        self.samples = {key: value for key, value in self.samples.items()
            if now - timedelta(days=60) <= key[0] <= now}
        return len(self.samples) != before

    def save(self):
        if self.error:
            raise ValueError(self.error)
        atomic_write_json(self.path, {'samples': [dict(minute=stamp.isoformat(), project_id=project_id, source=source)
            for stamp, project_id, source in sorted(self.samples)]})

    def clear(self):
        self.samples = {}
        self.error = None
        self.save()

    def preferred_hours(self, now=None):
        """Au moins trois dates et cinq minutes observées par date dans une heure."""
        now = now or datetime.now()
        evidence = defaultdict(lambda: defaultdict(set))
        for stamp, _, _ in self.samples:
            if now - timedelta(days=60) <= stamp <= now:
                evidence[stamp.hour][stamp.date()].add(stamp.minute)
        return sorted(hour for hour, dates in evidence.items() if sum(len(minutes) >= 5 for minutes in dates.values()) >= 3)

    def recent_project(self, now=None, sources=None):
        now = now or datetime.now()
        recent = [key for key in self.samples if timedelta(0) <= now - key[0] <= timedelta(minutes=10)
            and (sources is None or key[2] in sources)]
        return max(recent, key=lambda key: key[0])[1] if recent else None

    def minutes_today(self, now=None):
        now = now or datetime.now()
        return len({stamp for stamp, _, _ in self.samples if stamp.date() == now.date() and stamp <= now})
