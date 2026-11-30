from pathlib import Path
from datetime import datetime
from uuid import uuid4
import tempfile
import wave
from PySide6.QtCore import QFile, QIODevice, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextEdit,
                              QFileDialog, QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView)
from config.settings import DATA_DIR, DB_PATH
from services.ai_service import AIService
from services.ai_providers import PROVIDERS, audio_available, audio_hint, configuration, provider_id
from ui.async_job import AsyncJob
from ui.task_dialog import TaskDialog


class CaptureDialog(QDialog):
    tasks_saved = Signal()

    def __init__(self, task_service, project_service, settings, context, parent=None):
        super().__init__(parent)
        self.task_service, self.project_service, self.settings, self.context = task_service, project_service, settings, context
        self.job = None; self.audio = None; self.raw = None; self.filename = None
        self.recordings_dir = DATA_DIR / 'recordings'
        self.archive_audio = None
        self.drafts = []
        self.saved_rows = set()
        self.auto_extract_pending = False
        self.closing = False
        self.storage = tempfile.TemporaryDirectory(prefix='djouman-voice-')
        self.setWindowTitle('Dicter les tâches de ma journée')
        self.resize(950, 700)
        layout = QVBoxLayout(self)
        provider = PROVIDERS[provider_id(settings)]
        notice = QLabel(f'Fournisseur : {provider.name}. Adresse : {configuration(settings)["base_url"]}. '
                        'À l’arrêt du micro, l’audio est conservé puis envoyé à ce serveur pour transcription. '
                        'Le texte et les noms des projets sont ensuite envoyés pour détecter les tâches et les horaires. '
                        'Vérifiez la liste puis enregistrez les tâches cochées. Micro limité à 60 secondes. '
                        + audio_hint(provider_id(settings)))
        notice.setWordWrap(True); layout.addWidget(notice)
        bar = QHBoxLayout()
        self.record_button = QPushButton('Enregistrer au micro'); self.record_button.clicked.connect(self.toggle_record)
        self.import_button = QPushButton('Choisir un fichier audio'); self.import_button.clicked.connect(self.choose_file)
        self.transcribe_button = QPushButton('Transcrire et détecter les tâches'); self.transcribe_button.clicked.connect(self.transcribe)
        for button in (self.record_button, self.import_button, self.transcribe_button): bar.addWidget(button)
        layout.addLayout(bar)
        self.audio_path = QLabel('Aucun fichier audio sélectionné.'); self.audio_path.setWordWrap(True)
        self.audio_path.setTextFormat(Qt.PlainText); self.audio_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.audio_path)
        folder = QPushButton('Ouvrir le dossier des enregistrements'); folder.clicked.connect(self.open_recordings)
        layout.addWidget(folder)
        self.text = QTextEdit(); self.text.setPlaceholderText('Exemple : Personnel, appeler le dentiste demain à 10 h, pendant 20 minutes.'); layout.addWidget(self.text)
        self.status = QLabel('Vous pouvez aussi saisir ou coller une phrase.'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.prepare = QPushButton('Détecter les tâches et les horaires avec l’IA'); self.prepare.clicked.connect(self.extract); layout.addWidget(self.prepare)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(['Garder', 'Tâche', 'Mode / projet', 'Début', 'Fin', 'Durée', 'À vérifier'])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(self.edit_draft)
        layout.addWidget(self.table)
        self.save_button = QPushButton('Enregistrer les tâches cochées'); self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_selected); layout.addWidget(self.save_button)
        destination = QLabel(f'Tâches : {DB_PATH}\nRetrouvez-les dans Personnel ou Projets / Développement, et dans Ma journée selon leurs dates. '
                             'Double-cliquez une ligne pour corriger sa fiche avant de l’enregistrer.')
        destination.setWordWrap(True); destination.setTextFormat(Qt.PlainText); layout.addWidget(destination)
        self.limit = QTimer(self); self.limit.setSingleShot(True); self.limit.timeout.connect(self.stop_record)
        self.update_audio_controls()

    def update_audio_controls(self):
        config = configuration(self.settings)
        supported = audio_available(provider_id(self.settings), config)
        for button in (self.transcribe_button, self.record_button, self.import_button):
            button.setEnabled(supported)
            button.setToolTip('' if supported else 'Transcription indisponible pour ce fournisseur. Saisissez une phrase.')

    def busy(self):
        # Les résultats et finished peuvent encore attendre dans la file Qt
        # alors que le fil a déjà terminé son exécution.
        return self.job is not None

    def run_job(self, action, callback):
        if self.busy(): return
        self.prepare.setEnabled(False); self.transcribe_button.setEnabled(False)
        self.import_button.setEnabled(False); self.record_button.setEnabled(False)
        self.table.setEnabled(False); self.save_button.setEnabled(False)
        self.status.setText('Traitement en cours…')
        self.job = AsyncJob(action, self)
        self.job.result_ready.connect(callback); self.job.failed.connect(self.status.setText)
        self.job.finished.connect(self.ready); self.job.finished.connect(self.job.deleteLater)
        self.job.start()

    def ready(self):
        self.job = None
        if hasattr(self, "pending_draft"):
            QTimer.singleShot(0, self.open_review)
        for button in (self.prepare, self.transcribe_button, self.import_button, self.record_button): button.setEnabled(True)
        self.update_audio_controls()
        self.table.setEnabled(True); self.save_button.setEnabled(bool(self.drafts) and len(self.saved_rows) < len(self.drafts))
        if self.auto_extract_pending:
            self.auto_extract_pending = False
            QTimer.singleShot(0, self.extract)

    def open_recordings(self):
        try:
            self.recordings_dir.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.recordings_dir)))
        except OSError:
            self.status.setText('Impossible d’ouvrir le dossier des enregistrements.')

    def choose_file(self):
        provider = PROVIDERS[provider_id(self.settings)]
        formats = ' '.join('*' + suffix for suffix in provider.audio_formats)
        name, _ = QFileDialog.getOpenFileName(self, 'Audio à transcrire', '', f'Audio ({formats})')
        if name:
            self.filename = name; self.archive_audio = None
            self.audio_path.setText('Fichier sélectionné : ' + name)
            self.status.setText('Cliquez sur Transcrire et détecter les tâches.')

    def transcribe(self):
        if self.busy(): return
        if not self.filename:
            self.status.setText('Enregistrez ou choisissez d’abord un fichier.'); return
        filename = self.filename
        self.clear_drafts()
        self.run_job(lambda: AIService(self.settings).transcribe(filename), self.transcribed)

    def transcribed(self, text):
        self.text.setPlainText(text)
        self.auto_extract_pending = True
        self.status.setText('Transcription terminée. Détection des tâches et des horaires…')
        if self.archive_audio:
            try:
                self.archive_audio.with_suffix('.txt').write_text(text, encoding='utf-8')
            except OSError:
                self.status.setText('Transcription reçue, mais sa copie texte n’a pas pu être enregistrée.')

    def extract(self):
        if self.busy() or self.closing: return
        text = self.text.toPlainText()
        projects = self.project_service.get_all_projects()
        self.clear_drafts()
        self.run_job(lambda: AIService(self.settings).extract_tasks(text, projects, self.context), self.show_drafts)

    def clear_drafts(self):
        self.drafts = []
        self.saved_rows = set()
        self.table.setRowCount(0)
        self.save_button.setEnabled(False)

    def show_drafts(self, drafts):
        self.drafts = drafts
        self.saved_rows = set()
        self.table.setRowCount(len(drafts))
        projects = {p.id: p.name for p in self.project_service.get_all_projects()}
        for row, draft in enumerate(drafts):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            check.setCheckState(Qt.Checked)
            self.table.setItem(row, 0, check)
            mode = 'Personnel' if draft['context'] == 'personal' else 'Développement'
            if draft['project_id'] in projects: mode += ' / ' + projects[draft['project_id']]
            values = [draft['title'], mode,
                draft['start_date'].strftime('%d/%m/%Y %H:%M') if draft['start_date'] else 'Sans horaire',
                draft['end_date'].strftime('%d/%m/%Y %H:%M') if draft['end_date'] else '—',
                f"{draft['duration']} min" if draft['duration'] else '—', ' · '.join(draft['questions'])]
            for column, value in enumerate(values, 1): self.table.setItem(row, column, QTableWidgetItem(value))
        self.status.setText(f'{len(drafts)} tâche(s) détectée(s). Vérifiez les horaires et les modes, puis enregistrez les lignes cochées.'
                            if drafts else 'Aucune tâche détectée. Précisez la transcription puis relancez la détection.')

    def save_selected(self):
        saved = 0
        errors = []
        for row, draft in enumerate(self.drafts):
            if row in self.saved_rows or self.table.item(row, 0).checkState() != Qt.Checked: continue
            fields = {key: value for key, value in draft.items() if key != 'questions'}
            if self.task_service.create_task(**fields) is None:
                errors.append(draft['title'] + ' : ' + (self.task_service.last_error or 'Enregistrement impossible'))
            else:
                self.mark_saved(row); saved += 1
        if saved: self.tasks_saved.emit()
        self.status.setText(f'{saved} tâche(s) enregistrée(s). Consultez Ma journée ou la liste du mode correspondant.'
                            + ('\n' + '\n'.join(errors) if errors else ''))
        self.save_button.setEnabled(len(self.saved_rows) < len(self.drafts))

    def mark_saved(self, row):
        self.saved_rows.add(row)
        item = self.table.item(row, 0)
        item.setCheckState(Qt.Unchecked); item.setFlags(Qt.NoItemFlags); item.setText('Enregistrée')
        self.save_button.setEnabled(len(self.saved_rows) < len(self.drafts))

    def edit_draft(self, row, column):
        if row in self.saved_rows: return
        self.review_row = row
        self.pending_draft = self.drafts[row]
        self.open_review()

    def review(self, draft):
        # La fiche est ouverte après la fin du worker, pour permettre sa fermeture sûre.
        self.pending_draft = draft


    def open_review(self):
        draft = self.pending_draft
        del self.pending_draft
        dialog = TaskDialog(self.task_service, self.project_service, settings_service=self.settings,
                            parent=self, default_context=draft['context'])
        dialog.title_input.setText(draft['title'])
        dialog.description_input.setPlainText(draft['description'] or '')
        dialog.domain_combo.setCurrentText(draft['domain'] or '')
        dialog.kind_combo.setCurrentIndex(dialog.kind_combo.findData(draft['kind']))
        dialog.location_input.setText(draft['location'] or '')
        dialog.priority_combo.setCurrentIndex(dialog.priority_combo.findData(draft['priority']))
        dialog.project_combo.setCurrentIndex(max(0, dialog.project_combo.findData(draft['project_id'])))
        dialog.duration_input.setValue(draft['duration'] or 0)
        if 'task_type' in draft: dialog.type_combo.setCurrentText(draft['task_type'])
        dialog.enable_start_date.setChecked(bool(draft['start_date']))
        if draft['start_date']:
            dialog.enable_start_date.setChecked(True); dialog.start_date_input.setDateTime(draft['start_date'])
        if draft['end_date']: dialog.end_date_input.setDateTime(draft['end_date'])
        if draft['due_date']:
            dialog.enable_due_date.setChecked(True); dialog.due_date_input.setDateTime(draft['due_date'])
        if draft['questions']:
            warning = QLabel('À vérifier : ' + ' · '.join(draft['questions'])); warning.setWordWrap(True)
            warning.setTextFormat(Qt.PlainText)
            dialog.layout().insertWidget(0, warning)
        if dialog.exec() == QDialog.Accepted:
            self.tasks_saved.emit()
            if hasattr(self, 'review_row'):
                self.mark_saved(self.review_row)
                self.status.setText('Tâche enregistrée. Vous pouvez enregistrer les autres lignes cochées.')
            else:
                self.accept()
        if hasattr(self, 'review_row'): del self.review_row

    def toggle_record(self):
        if self.audio:
            self.stop_record(); return
        try:
            from PySide6.QtMultimedia import QAudioSource, QAudioFormat, QMediaDevices
            device = QMediaDevices.defaultAudioInput()
            if device.isNull(): raise ValueError('Aucun microphone disponible')
            fmt = QAudioFormat(); fmt.setChannelCount(1); fmt.setSampleFormat(QAudioFormat.Int16)
            for rate in (16000, 48000, 44100):
                fmt.setSampleRate(rate)
                if device.isFormatSupported(fmt): break
            else: raise ValueError('Le microphone ne fournit pas un format PCM compatible')
            self.rate = fmt.sampleRate()
            self.raw = QFile(str(Path(self.storage.name) / 'recording.pcm'))
            if not self.raw.open(QIODevice.WriteOnly): raise ValueError('Enregistrement temporaire impossible')
            self.audio = QAudioSource(device, fmt, self); self.audio.start(self.raw)
            self.filename = None; self.archive_audio = None
            self.record_button.setText('Arrêter l’enregistrement'); self.status.setText('Micro actif · arrêt automatique après 60 secondes')
            self.prepare.setEnabled(False); self.import_button.setEnabled(False); self.transcribe_button.setEnabled(False)
            self.table.setEnabled(False); self.save_button.setEnabled(False)
            self.limit.start(60000)
        except (ValueError, RuntimeError) as error:
            self.status.setText(str(error))

    def stop_record(self, process=True):
        if not self.audio: return
        self.limit.stop(); self.audio.stop(); self.audio.deleteLater(); self.audio = None
        self.raw.close(); self.raw = None
        raw = (Path(self.storage.name) / 'recording.pcm').read_bytes()
        self.record_button.setText('Enregistrer au micro'); self.ready()
        if not raw:
            self.status.setText('Aucun son enregistré. Vérifiez les permissions du microphone.'); return
        try:
            self.recordings_dir.mkdir(parents=True, exist_ok=True)
            target = self.recordings_dir / (datetime.now().strftime('%Y-%m-%d_%H-%M-%S_') + uuid4().hex[:8] + '.wav')
            with wave.open(str(target), 'wb') as stream:
                stream.setnchannels(1); stream.setsampwidth(2); stream.setframerate(self.rate); stream.writeframes(raw)
        except (OSError, wave.Error):
            self.status.setText('Impossible de conserver l’audio. Vérifiez le dossier des enregistrements.'); return
        self.filename = str(target); self.archive_audio = target
        self.audio_path.setText('Audio conservé : ' + str(target))
        self.status.setText('Audio enregistré. Transcription puis détection des tâches…')
        if process: self.transcribe()

    def done(self, result):
        if self.busy():
            self.status.setText('Attendez la fin du traitement avant de fermer.'); return
        self.closing = True
        self.stop_record(process=False); self.storage.cleanup(); super().done(result)

    def closeEvent(self, event):
        if self.busy(): event.ignore()
        else:
            self.closing = True
            self.stop_record(process=False); self.storage.cleanup(); event.accept()
