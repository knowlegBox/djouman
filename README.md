# Djouman — Gestion de projets et concentration

Djouman est une application de bureau Python avec **PySide6** et **SQLite/SQLAlchemy**.
Elle regroupe projets, tâches et sous-tâches, Kanban, backlog et sprint, diagramme de
Gantt, suivi du temps, tableau de bord et rappels plein écran.

## Deux modes, un emploi du temps commun

Le sélecteur de la barre latérale permet de passer de **Personnel** à
**Projets / Développement**. Le dernier mode choisi est conservé. Les tâches déjà
présentes sont classées dans Projets lors de la migration du schéma vers la version 2.

- En mode Personnel, les tâches peuvent être classées dans un domaine libre
  (Santé, Maison, Administratif, etc.), sans projet obligatoire. Le formulaire
  masque les champs de développement ; le filtre Domaine permet de retrouver
  les tâches concernées.
- Le mode Projets conserve le Kanban, le sprint, les projets et le Gantt.
- **Ma journée** et **Ma semaine** réunissent les tâches des deux modes, avec
  un filtre permettant de choisir Personnel, Projets ou les deux. La semaine va
  du lundi au dimanche ; les boutons Précédent et Suivant permettent de naviguer.
- Le formulaire distingue le **créneau prévu** (début et fin) de la **date limite**.
  Modifier un créneau ne modifie pas la date limite. Les vues affichent les tâches
  actives prévues sur la période ou ayant une échéance sur celle-ci, ainsi que
  des sections pour les échéances dépassées et les tâches sans date.
- Double-cliquer une tâche dans l'agenda ouvre sa fiche pour la planifier,
  la modifier ou la terminer. Modifier le mode dans cette fiche conserve la tâche
  et ses sous-tâches ; un passage en Personnel la détache de son ancien projet.

## Rendez-vous et répétitions

Le formulaire permet de choisir **Tâche** ou **Rendez-vous**, avec un lieu facultatif.
Un rendez-vous exige un début et une fin valides. Les répétitions peuvent être
quotidiennes, hebdomadaires ou mensuelles, avec une date de fin facultative.
Le 31 d'un mois est ramené au dernier jour des mois plus courts, puis revient au
31 lorsque le mois le permet.

Chaque occurrence est indépendante : modifier la première ou une suivante ne
change pas le modèle de la série. Supprimer une occurrence l'annule et conserve
l'exception pour éviter sa réapparition. **Arrêter les répétitions à venir** annule
les occurrences futures non terminées et empêche d'en générer de nouvelles ;
l'historique est conservé. Pour changer le rythme ou le modèle de toute la série,
arrêter celle-ci puis créer une nouvelle série. La génération couvre 60 jours par
défaut, puis la période consultée, avec un maximum d'un an à partir d'aujourd'hui.
Les sous-tâches ajoutées à une occurrence restent propres à cette occurrence.

## Suivi par projet

Le tableau de bord affiche l'état du projet, son pourcentage, les tâches terminées,
en cours, bloquées, prévues dans les sept prochains jours et en retard sur leur
échéance. Double-cliquer un indicateur ouvre la liste concernée, puis une tâche.
Les tâches annulées, les rendez-vous et les sous-tâches sont exclus du pourcentage.
Un projet sans tâche est « Non évalué ». Le pourcentage compte des tâches déclarées,
pas la qualité ni l'état réel du code. Un projet peut être **clôturé** explicitement
dans sa fiche ; 100 % ne le clôture pas automatiquement.

## IA facultative et capture vocale

Dans **Paramètres**, choisir le fournisseur, son adresse API et ses modèles,
activer les envois IA puis enregistrer la configuration. Les fournisseurs proposés
sont **OpenAI, Google Gemini, DeepSeek, Qwen (Alibaba Cloud), Mistral, Groq,
OpenRouter, Ollama, LM Studio** et **Autre API compatible OpenAI**.
Les modèles et adresses sont modifiables ; chaque fournisseur conserve sa configuration.
Pour Qwen, remplacer `WORKSPACE_ID` dans l’adresse par l’identifiant de son espace
Alibaba Cloud et utiliser l’adresse correspondant à sa région.
La clé est conservée dans le Gestionnaire d'identifiants Windows,
avec une entrée distincte par profil, fournisseur et adresse personnalisée ; elle n'est jamais écrite dans le JSON, le
dépôt ou l'exécutable. Le bouton Supprimer la clé désactive aussi l'IA. Le stockage
sécurisé de cette version cible Windows, sans repli vers un fichier en clair.

Le modèle texte par défaut est `gpt-4.1-mini`, avec des sorties structurées, et le
modèle vocal `gpt-transcribe` pour OpenAI. Les modèles restent configurables selon les accès du
compte. **Tester la connexion** effectue un court appel au modèle texte, éventuellement facturé.
Les services distants nécessitent Internet et peuvent facturer les appels sur le compte API personnel.

Pour travailler **en local**, démarrer Ollama ou le serveur de LM Studio, puis
choisir ce fournisseur et saisir le nom exact du modèle installé (ex. `qwen3:8b`
pour Ollama ; remplacer `local-model` par l’identifiant chargé dans LM Studio).
Les adresses initiales sont `http://localhost:11434/v1` et `http://localhost:1234/v1`.
La clé est facultative pour ces serveurs et pour l’API personnalisée.
Avec un modèle installé et exécuté localement, la préparation des fiches peut fonctionner
sans Internet. Une adresse distante envoie les données au serveur indiqué.
Les serveurs distants utilisent HTTPS ; HTTP est accepté sur la boucle locale.

La transcription est intégrée pour **OpenAI, Groq, Gemini et DeepSeek**, ainsi que pour une API personnalisée
si un modèle vocal et une route `audio/transcriptions` compatibles sont disponibles.
Gemini utilise son API de conversation avec une entrée audio et la même clé API ;
le modèle vocal initial est `gemini-2.5-flash`. L’import Gemini accepte WAV et MP3,
avec une limite de 14 Mo pour garder la requête encodée sous 20 Mo.
DeepSeek utilise son API ASR dédiée avec la même clé API, sans modèle vocal à choisir.
L’import accepte le WAV PCM 16 bits ou l’Ogg Opus, au maximum 8 Mo et 120 secondes ;
le français est détecté automatiquement. Le micro intégré produit du WAV compatible.
Les restrictions et paramètres suivent les documentations
[Gemini](https://ai.google.dev/gemini-api/docs/openai#audio-understanding) et
[DeepSeek ASR](https://api-docs.deepseek.com/guides/asr/).
Les anciennes configurations Gemini sans modèle vocal reçoivent le modèle initial automatiquement.
Les autres fournisseurs utilisent la saisie de texte ; les boutons audio sont désactivés.
Il n’y a pas de bascule automatique vers un autre fournisseur.

Le bouton **Voix / Phrase avec IA** accepte une phrase saisie, un fichier audio
(maximum 20 Mo, ou la limite inférieure du fournisseur indiquée ci-dessus), ou un enregistrement micro de 60 secondes maximum. L'enregistrement
ne démarre qu'au clic. À l'arrêt du micro, l'audio est conservé puis transcrit automatiquement ;
le texte et les noms des projets sont ensuite envoyés pour détecter **toutes les tâches**
de la dictée (30 maximum), leurs horaires, leur durée et leur mode Personnel ou
Projets / Développement. Pour un fichier importé, cliquer sur **Transcrire et détecter les tâches**.
La transcription reste modifiable et le bouton **Détecter les tâches et les horaires avec l'IA**
permet de relancer l'analyse. Sans date précisée, une heure désigne aujourd'hui ; sans
horaire exprimé, la tâche reste sans créneau. Les ambiguïtés sont signalées, les projets
inconnus et les réponses invalides ou tronquées sont refusés.

La liste permet de décocher les demandes à ignorer, puis **Enregistrer les tâches cochées**
les ajoute dans les modes correspondants et dans l'agenda selon leurs dates.
Un double-clic ouvre une fiche pour corriger et enregistrer une tâche individuellement.
Une erreur sur une ligne laisse les autres sauvegardes acquises ; une nouvelle tentative
sur la même liste ne recrée pas les lignes déjà enregistrées.
Aucun outil ni commande système n'est exécuté depuis la dictée.

Les enregistrements WAV du micro sont conservés dans **`%APPDATA%\Djouman\recordings`**
(ou `recordings` dans le profil choisi par `DJOUMAN_DATA_DIR`), avec une copie `.txt`
de la transcription lorsqu'elle réussit. Le chemin exact est affiché dans la fenêtre ;
**Ouvrir le dossier des enregistrements** permet de les retrouver et de les supprimer.
Seul le fichier PCM intermédiaire est temporaire. Les fichiers importés ne sont pas modifiés.
Fermer la capture pendant l'enregistrement conserve l'audio sans lancer d'envoi.
Les tâches sont stockées dans `todo.db` du profil et également dans `.djouman/tasks.json`
lorsqu'elles sont liées à un projet disposant d'un dossier local. Il n'y a pas d'écoute permanente.
Les requêtes tournent hors du fil de l'interface et utilisent un délai réseau de 30 secondes.
En cas d'échec, utiliser le formulaire manuel reste possible. Aucun moteur de transcription
locale n’est embarqué ; un serveur audio compatible peut être configuré via l’API personnalisée.

## Propositions de planning

Depuis Ma journée ou Ma semaine, **Proposer un planning à valider** propose des
créneaux aux tâches non planifiées dont la durée est renseignée. Les tâches bloquées
et les rendez-vous ne sont pas déplacés. Tous les contextes sont pris en compte pour
éviter de réserver deux fois le même temps. Les plages journalières et l'inclusion
du week-end sont réglables. Une pause de 12 h à 13 h et dix minutes de marge après
chaque proposition sont réservées ; une échéance n'est pas dépassée silencieusement.

Les propositions doivent être cochées puis appliquées. Les conflits et les données
modifiées depuis le calcul sont revérifiés à l'enregistrement. Les tâches impossibles
à placer restent affichées avec leur raison. Le calcul est déterministe et local :
il ne nécessite ni clé API ni envoi de l'agenda à un fournisseur.

## Développement : suivi local et planning adapté

Dans **Ma journée** ou **Ma semaine**, le panneau **Développement et planning local**
permet d’activer le suivi des dossiers des projets enregistrés. Djouman doit rester ouvert.
Toutes les 30 secondes, une analyse en arrière-plan compare uniquement les dates de
modification et tailles des fichiers de code ; sa première lecture sert de référence.
Les dossiers cachés, `.git`, `.djouman`, les dépendances, caches et répertoires de
compilation courants sont ignorés. Les liens symboliques et jonctions ne sont pas suivis.
Une analyse incomplète, inaccessible ou dépassant 50 000 entrées est signalée et ne
produit pas d’activité. Les projets archivés ou clôturés sont exclus.

Les modifications sont des **indices**, y compris celles effectuées par un outil ou
un assistant : elles ne prouvent pas une présence humaine et ne démarrent pas le minuteur.
Pour inclure lecture et réflexion, sélectionner un projet puis **Je développe** ;
terminer cette session avec le même bouton. Le minuteur existant d’une tâche de
développement contribue aussi au suivi lorsqu’un projet lui est associé.
Le suivi est désactivable et l’historique effaçable depuis ce panneau.

Seuls le projet, la minute locale et la source de l’observation sont conservés dans
`development_activity.json` du profil utilisateur. Aucun contenu de code, nom de fichier
ni frappe clavier n’est enregistré dans cet historique ; aucun appel IA ou réseau
n’est effectué par le suivi. Les observations sont dédupliquées par minute et
conservées sur une fenêtre glissante de 60 jours, avec nettoyage au démarrage et lors du suivi.

La plage initiale de développement est **20 h–23 h**, réglable. Avec l’option
d’apprentissage activée, une heure devient habituelle après au moins cinq minutes
observées pendant cette heure, sur trois dates distinctes dans les 60 derniers jours.
Les heures apprises remplacent alors la plage initiale. Les modifications ne permettent
pas de mesurer précisément le temps de travail ; les minutes affichées sont des minutes observées.

**Proposer un planning adapté au développement** ouvre un aperçu comprenant l’ancien
créneau, le nouveau et le motif. Les tâches en mode Projets de type `feature`, `bug`,
`refactor`, `test` ou `hotfix` sont classées comme développement. Elles sont proposées
dans les plages de code ; les autres tâches sont proposées en dehors. Une activité
récente ou une session active réserve aussi une heure prochaine au projet concerné.
Les horaires généraux sont réglables dans l’aperçu, initialement de 9 h à 23 h en mode adapté.

Le calcul peut déplacer les tâches futures flexibles sur la période affichée, selon
échéance et priorité dans chaque catégorie. Il conserve les rendez-vous, répétitions,
tâches en cours (y compris celles avec un minuteur actif) ou bloquées, horaires passés et tâches portant l’option **Créneau fixe**
dans leur fiche. Une tâche déjà prévue sans remplacement possible conserve son ancien
créneau, qui reste indisponible pour les autres propositions. Les durées, échéances,
pause déjeuner, marges et choix d’inclure les week-ends continuent de s’appliquer.

L’option **Préparer automatiquement les déplacements · validation obligatoire** est
activée par défaut lorsque le suivi local est utilisé. Après détection d’activité
(fichiers, minuteur ou « Je développe »), Djouman prépare un planning sur les sept
prochains jours, de 9 h à 23 h, hors week-ends. Une notification en bas de la fenêtre,
accessible depuis les différentes vues, indique le nombre de créneaux et de déplacements
à valider. Cliquer dessus ouvre la proposition déjà préparée, avec les horaires avant/après.
**Appliquer les créneaux cochés** effectue les déplacements validés ; **Refuser cette
proposition**, fermer l’aperçu ou le bouton de refus de la notification conserve les horaires.
Le bouton **Recalculer** permet de rafraîchir explicitement une proposition devenue obsolète.
Les propositions en attente ne sont pas remplacées pendant la consultation.
Pour limiter les sollicitations, un projet ne déclenche pas un nouveau calcul plus
d’une fois toutes les dix minutes ; une acceptation ou un refus relance ce délai.
Désactiver le suivi ou l’option automatique annule la proposition en attente.

Les déplacements sont ainsi préparés automatiquement, puis appliqués après validation.
Les lignes cochées sont contrôlées
ensemble : décocher un déplacement ne libère pas son ancien créneau. Les dates sont
publiées sous verrou dans les fichiers des projets puis validées en base ; une erreur
d’écriture déclenche une tentative de restauration des anciennes dates. Si cette
restauration échoue aussi, l’application demande de vérifier les fichiers avant de recalculer.


## Installation sous Windows

Utiliser Python 3.13 ou 3.14. Les vérifications de cette version utilisent Python 3.14.
Depuis la racine du dépôt, dans PowerShell :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

`run.bat` et `run.vbs` privilégient `.venv`, puis l'ancien dossier `venv`.
`requirement.txt` reste un alias de compatibilité ; le fichier de référence est
`requirements.txt`.

Pour reproduire exactement l'environnement de validation Windows/Python 3.14 :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev-lock.txt
```

## Développement et tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Pour vérifier le démarrage complet sans laisser une fenêtre ouverte :

```powershell
$env:DJOUMAN_DATA_DIR = "$PWD\build\smoke-profile"
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe main.py --smoke-test
```

Utiliser un nouveau terminal pour reprendre l'application avec le profil habituel.

Les tests utilisent un profil temporaire et Qt en mode hors écran. Ils ne modifient
pas les données de l'utilisateur. Ils couvrent la synchronisation, les fichiers
invalides, les écritures concurrentes, les migrations, les rappels, les sessions
de travail et l'ouverture de la fenêtre principale.

## Stockage et migration

Les données utilisateur sont enregistrées dans `%APPDATA%\Djouman` sous Windows
et `~/.Djouman` sur les autres systèmes. `DJOUMAN_DATA_DIR` permet de choisir un
autre dossier, notamment pour les tests et les profils de démonstration.

Au démarrage, les colonnes absentes des anciennes bases SQLite sont ajoutées sans
supprimer de données. Une sauvegarde `todo.db.<horodatage>.bak` est créée avant
ces modifications. La version du schéma est enregistrée dans `schema_version`.
La version courante du schéma est 4. Les migrations automatiques sont additives ; un renommage ou une suppression de
colonne nécessiterait une migration dédiée.

## Synchronisation des projets

Un projet associé à un dossier local utilise `.djouman/tasks.json`. Les listes
`tasks` et `epics` sont toutes deux prises en charge, y compris lorsqu'elles
coexistent. Les métadonnées inconnues sont conservées.

- Chaque tâche et sous-tâche reçoit un `id` UUID stable, conservé lors des renommages.
  Les anciens documents sans UUID sont normalisés au premier import. La liaison
  par titre sert uniquement à rattacher les anciennes entrées SQLite sans UUID.
- Pour supprimer une tâche ou sous-tâche depuis un outil externe, conserver son
  objet avec `"deleted": true`. Les marqueurs empêchent sa réapparition.
  Retirer simplement un objet du JSON ne supprime pas sa copie SQLite.
- Les créations et modifications effectuées dans Djouman sont publiées dans le
  JSON. Seuls les champs modifiés localement remplacent les valeurs du document ;
  une modification distante d'un autre champ est conservée. Si le même champ a
  changé des deux côtés, la modification locale explicitement enregistrée gagne.
- Le document est publié avant le commit SQLite. Après une interruption entre les
  deux opérations, le prochain import rejoue les données JSON et les suppressions.
- Lors d'un déplacement entre projets, la destination est publiée avant le marqueur
  de suppression dans la source. Une interruption entre les deux publications peut
  laisser deux copies récupérables ; les deux fichiers ne forment pas une transaction
  atomique commune.
- Un fichier JSON invalide est conservé et la synchronisation est interrompue.
  L'erreur apparaît dans la barre d'état lors du chargement des tâches.
- Les écritures utilisent un fichier temporaire, une synchronisation sur disque
  et un remplacement atomique. Les transactions Djouman partagent un verrou
  interprocessus ; une modification externe détectée pendant la transaction fait
  échouer l'écriture au lieu d'écraser cette modification.

Les outils externes doivent conserver les UUID et les marqueurs, relire le document
avant modification et publier par remplacement atomique. Pour une exclusion mutuelle
complète, ils doivent respecter le même verrou `.djouman/tasks.lock` ; un éditeur
qui ignore ce verrou peut encore écrire dans la courte fenêtre entre le contrôle
de version et le remplacement du fichier.

L'ajout d'un projet génère les instructions IA dans `.djouman/instructions.md` et
le raccourci dans `.agents/skills/djouman/SKILL.md`.

## Rappels et suivi du temps

Les tâches planifiées en attente ou en cours déclenchent un rappel plein écran.
Le bouton **Quitter** ferme le rappel ; il peut réapparaître après le délai de
relance configuré (5, 10, 15 ou 30 minutes). Ce rappel n'est pas un verrou de sécurité.
Le mode Focus et la validation d'une tâche restent accessibles dans l'interface.
Le suivi du temps arrête la session précédente au démarrage d'une nouvelle session
et ferme la session active à la fermeture normale de l'application.

## Distribution Windows

Installer les dépendances de développement, puis :

```powershell
.\build.bat
```

Le binaire autonome est généré dans **`dist/Djouman.exe`**, avec les ressources de
`assets` et l'icône intégrées. Les scripts doivent être lancés depuis un environnement
Python fonctionnel. Aucune installation de dépendances n'est effectuée par le script
de compilation.

`packaging/Djouman.spec` est la configuration PyInstaller de référence. Elle évite
d'embarquer une DLL ICU étrangère trouvée dans le `PATH`, qui pourrait empêcher Qt
de démarrer à la place de l'API ICU fournie par Windows.

Avec **Inno Setup 6.7 ou ultérieur** installé à son emplacement standard ou dans `build/tooling/InnoSetup` :

```powershell
.\build_installer.bat
```

L'installation se fait pour l'utilisateur courant sans droits administrateur.
L'installeur se trouve dans `installer_output/Setup_Djouman_v1.1.0.exe`.
`installer.iss` est la configuration de référence ; `setup.iss` l'inclut pour
compatibilité. Le lancement automatique Windows est une option de l'installeur ;
l'application ne l'active plus systématiquement à chaque exécution.

Le projet est une application graphique locale. Les fichiers Docker actuellement
présents sont des emplacements réservés et ne constituent pas un déploiement utilisable.
