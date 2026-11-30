# Changelog

## En cours — 2026-11-27

- Préparation automatique des déplacements après détection d’activité, notification globale, aperçu conservé jusqu’à décision, validation ou refus explicite et délai entre sollicitations.
- Suivi local facultatif des modifications de code, sessions « Je développe » et prise en compte du minuteur des tâches de développement.
- Historique de minutes observées sur 60 jours, horaires habituels appris sur trois dates distinctes et plage initiale réglable.
- Planning adapté avec déplacement des tâches flexibles hors des plages de code, aperçu avant/après et validation des lignes cochées ensemble.
- Option « Créneau fixe », protection des rendez-vous, répétitions et tâches en cours ; schéma SQLite version 4 avec migration additive et sauvegarde.
- Publication groupée des dates sous verrou, contrôle des données devenues obsolètes et restauration en cas d’échec d’écriture.

## [v1.1.0] - 2026-11-23

### Organisateur complet
- Synthèse par projet avec pourcentage explicite, listes détaillées et clôture manuelle.
- Rendez-vous à horaires fixes, lieu, répétitions quotidiennes/hebdomadaires/mensuelles et exceptions persistantes.
- Modèle de série figé : modifier une occurrence ne modifie pas les suivantes ; arrêt avec annulation des occurrences futures.
- Planification locale avec horaires réglables, pause et marges, validation explicite et contrôle des conflits.
- Clé OpenAI dans le coffre Windows, suppression et test de connexion ; modèles configurables.
- Capture micro volontaire, import audio, transcription, phrase structurée et fiche de validation.
- Travailleurs Qt non bloquants, erreurs réseau lisibles, aucun secret dans les exports.
- Schéma SQLite version 3 et installation par utilisateur.

## [v1.0.1] - Fondations

### Organisation personnelle
- Modes Personnel et Projets avec sélection persistante et migration des tâches existantes vers Projets.
- Domaines personnels libres, filtre par domaine et formulaire adapté au contexte.
- Agendas journée et semaine communs aux deux modes, navigation par période et accès aux fiches.
- Échéance distincte du créneau prévu, tâches sans date et échéances dépassées visibles dans l'agenda.
- Conservation du contexte, du domaine et de l'échéance dans la synchronisation JSON.

### Fiabilité et distribution
- Identifiants UUID stables pour les tâches et sous-tâches, marqueurs de suppression et fusion des champs modifiés.
- Écriture JSON atomique, verrou interprocessus et détection des modifications externes concurrentes.
- Conservation des fichiers JSON invalides et des anciennes copies de migration.
- Migrations SQLite additives avec sauvegarde et version de schéma.
- Fermeture systématique des sessions SQLAlchemy du suivi du temps.
- Correction du délai de relance et du nettoyage des rappels fermés.
- Tests isolés du profil utilisateur, dépendances de développement et environnement reproductible.
- Compilation Windows avec ressources embarquées, scripts de lancement indépendants du dossier courant et configuration Inno Setup unifiée.
- Respect de l'option de lancement automatique choisie dans l'installeur.

### Ajouté
- Synchronisation des tâches locales des projets avec `.djouman/tasks.json`.
- Génération des instructions destinées à l'assistant IA dans `.djouman/instructions.md` et du raccourci `/djouman` dans `.agents/skills/djouman/SKILL.md`.
- Planification des sous-tâches avec une date/heure de début et une durée ; l'heure de fin est calculée automatiquement.
- Affichage des horaires et de la durée des sous-tâches dans la fenêtre de gestion des tâches.
- Synchronisation des dates, horaires et durées des sous-tâches vers le fichier JSON du projet.

### Modifié
- Harmonisation du nom du projet dans la documentation et la configuration de stockage locale.
