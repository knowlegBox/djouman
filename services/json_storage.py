import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, List, Optional, Any

class JsonStorageService:
    """Service to handle reading and writing the .djouman.json file in a project directory."""
    
    FILE_NAME = "tasks.json"

    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.djouman_dir = self.project_path / ".djouman"
        self.file_path = self.djouman_dir / self.FILE_NAME
        
        # Migration automatique de l'ancienne structure
        old_file = self.project_path / ".djouman.json"
        if old_file.exists():
            self.djouman_dir.mkdir(parents=True, exist_ok=True)
            if not self.file_path.exists():
                import shutil
                shutil.move(str(old_file), str(self.file_path))
                print(f"📦 Migration de l'ancien fichier vers {self.file_path}")
            # Si les deux existent, conserver l'ancien fichier pour récupération.

    def _get_default_schema(self, project_name: str) -> Dict[str, Any]:
        return {
            "project_name": project_name,
            "tasks": []
        }

    def ensure_file_exists(self, project_name: str = "Nouveau Projet") -> None:
        """Crée le fichier avec le schéma par défaut s'il n'existe pas."""
        self.djouman_dir.mkdir(parents=True, exist_ok=True)
        with self.transaction() as data:
            if not self.file_path.exists():
                data["project_name"] = project_name

    def setup_ai_integration(self) -> None:
        """Met en place les fichiers pour l'automatisation IA (hooks et instructions)."""
        self.djouman_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. Création des instructions universelles
        instructions_path = self.djouman_dir / "instructions.md"
        instructions_content = (
            "# Instructions pour l'Assistant IA (Djouman)\n\n"
            "Tu agis en tant que Product Manager. Mon application Djouman se synchronise avec le fichier `.djouman/tasks.json`.\n"
            "Lorsque je te demande d'analyser ce projet :\n"
            "1. Lis le README.md et/ou parcours le code source.\n"
            "2. Découpe le projet en épopées (epics), tâches, et sous-tâches.\n"
            "3. Mets à jour le fichier `.djouman/tasks.json` de façon incrémentale, sans écraser les tâches déjà terminées.\n"
            "4. **RÈGLE CRITIQUE :** Tu dois STRICTEMENT utiliser la structure JSON suivante (qui reflète la base de données SQLite) :\n\n"
            "```json\n"
            "{\n"
            "  \"project_name\": \"Nom du projet\",\n"
            "  \"epics\": [\n"
            "    {\n"
            "      \"epic\": \"Nom de l'épopée (ex: Phase 1 - Fondations)\",\n"
            "      \"tasks\": [\n"
            "        {\n"
            "          \"title\": \"Titre concis de la tâche\",\n"
            "          \"description\": \"Description détaillée technique ou métier\",\n"
            "          \"type\": \"feature\", // Options: feature, bug, refactor, test, doc, hotfix\n"
            "          \"priority\": \"moyen\", // Options: faible, moyen, élevé\n"
            "          \"status\": \"pending\", // Options: pending, in_progress, completed, blocked, cancelled\n"
            "          \"command\": \"commande optionnelle pour exécuter cette tâche\",\n"
            "          \"duration\": 120, // Somme exacte des durées des sous-tâches (en minutes)\n"
            "          \"subtasks\": [\n"
            "            {\n"
            "              \"title\": \"Sous-tâche 1\",\n"
            "              \"status\": \"pending\",\n"
            "              \"duration\": 60 // Durée estimée en minutes par toi (l'IA)\n"
            "            },\n"
            "            {\n"
            "              \"title\": \"Sous-tâche 2\",\n"
            "              \"status\": \"pending\",\n"
            "              \"duration\": 60\n"
            "            }\n"
            "          ]\n"
            "        }\n"
            "      ]\n"
            "    }\n"
            "  ]\n"
            "}\n"
            "```\n\n"
            "Conserve toujours les champs `id` existants (UUID). Pour supprimer une tâche ou sous-tâche, conserve son objet avec `deleted: true`. Ne retire pas les marqueurs.\n"
            "Préserve les métadonnées inconnues et les deux listes `tasks` et `epics` si elles existent. Écris via un fichier temporaire puis remplacement atomique.\n"
            "5. Pour chaque sous-tâche, estime de manière réaliste le temps nécessaire en minutes (`duration`).\n"
            "6. La `duration` de la tâche parente DOIT être la somme mathématique exacte des durées de ses sous-tâches.\n"
            "7. Ne génère aucun autre texte d'accompagnement, retourne uniquement le JSON valide."
        )
        
        # Écriture forcée pour mettre à jour les instructions existantes
        with open(instructions_path, 'w', encoding='utf-8') as f:
            f.write(instructions_content)
        print(f"🤖 Mise à jour des instructions IA universelles : {instructions_path}")

        # 2. Création du Skill Antigravity (Raccourci /djouman)
        agents_dir = self.project_path / ".agents"
        skills_dir = agents_dir / "skills" / "djouman"
        skills_dir.mkdir(parents=True, exist_ok=True)
        
        skill_path = skills_dir / "SKILL.md"
        
        skill_content = (
            "---\n"
            "name: djouman\n"
            "description: Analyse le projet pour générer les tâches Djouman\n"
            "---\n"
            "# Initialisation de Djouman\n\n"
            "Lorsque l'utilisateur fait appel à toi via `/djouman`, tu dois :\n"
            "1. Prendre connaissance des règles écrites dans `.djouman/instructions.md`.\n"
            "2. Demander la permission à l'utilisateur : 'Veux-tu que j'analyse ce projet pour générer les tâches pour ce projet ?'\n"
            "3. Si oui, analyse le README et le code, puis mets à jour `.djouman/tasks.json`.\n"
        )
        
        # On force la maj du skill aussi pour être sûr qu'il pointe vers les bons dossiers
        with open(skill_path, 'w', encoding='utf-8') as f:
            f.write(skill_content)
        print(f"🪄 Mise à jour du raccourci Antigravity (/djouman) : {skill_path}")


    def read_data(self) -> Dict[str, Any]:
        """Lit et retourne le contenu du fichier JSON."""
        if not self.file_path.exists():
            return self._get_default_schema(self.project_path.name)
        
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("La racine du fichier de tâches doit être un objet JSON")
            for key in ("tasks", "epics"):
                if key in data and not isinstance(data[key], list):
                    raise ValueError(f"{key} doit être une liste")
            return data
        except json.JSONDecodeError:
            raise ValueError(f"JSON invalide : {self.file_path}. Le fichier est conservé.") from None

    def write_data(self, data: Dict[str, Any]) -> None:
        """Écrit les données dans le fichier JSON."""
        with self.transaction() as current:
            current.clear()
            current.update(data)

    def _atomic_write(self, data):
        from utils.atomic_json import atomic_write_json
        atomic_write_json(self.file_path, data)

    @contextmanager
    def transaction(self):
        """Verrou interprocessus et contrôle optimiste des éditeurs externes.

        Toute modification doit être calculée dans ce contexte. Un éditeur externe
        doit également utiliser un remplacement atomique et conserver les UUID.
        """
        self.djouman_dir.mkdir(parents=True, exist_ok=True)
        lock_path = self.djouman_dir / "tasks.lock"
        with open(lock_path, "a+b") as lock:
            lock.seek(0, os.SEEK_END)
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            deadline = time.monotonic() + 5
            while True:
                try:
                    lock.seek(0)
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Fichier occupé : {self.file_path}")
                    time.sleep(0.05)
            try:
                original = self.file_path.read_bytes() if self.file_path.exists() else None
                data = self.read_data()
                before = json.dumps(data, sort_keys=True, ensure_ascii=False)
                yield data
                if original is None or json.dumps(data, sort_keys=True, ensure_ascii=False) != before:
                    latest = self.file_path.read_bytes() if self.file_path.exists() else None
                    if latest != original:
                        raise RuntimeError("Le fichier JSON a changé pendant la synchronisation. Réessayez.")
                    self._atomic_write(data)
            finally:
                lock.seek(0)
                if os.name == "nt":
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock, fcntl.LOCK_UN)

    def get_tasks(self) -> List[Dict[str, Any]]:
        """Retourne la liste des tâches."""
        data = self.read_data()
        return data.get("tasks", [])

    def add_task(self, task: Dict[str, Any]) -> None:
        """Ajoute une nouvelle tâche."""
        from .task_sync import identity
        with self.transaction() as data:
            identity(task)
            data.setdefault("tasks", []).append(task)

    def update_task(self, task_id: str, updated_task: Dict[str, Any]) -> bool:
        """Met à jour une tâche existante. Retourne True si modifiée, False sinon."""
        from .task_sync import nodes
        with self.transaction() as data:
            for task in nodes(data):
                if task.get("id") == task_id:
                    task.update(updated_task)
                    task["id"] = task_id
                    return True
        return False

    def delete_task(self, task_id: str) -> bool:
        """Supprime une tâche. Retourne True si supprimée, False sinon."""
        from .task_sync import nodes
        with self.transaction() as data:
            for task in nodes(data):
                if task.get("id") == task_id:
                    task["deleted"] = True
                    return True
        return False
