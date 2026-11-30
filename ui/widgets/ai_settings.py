from PySide6.QtWidgets import QWidget, QFormLayout, QLineEdit, QPushButton, QLabel, QCheckBox, QComboBox, QHBoxLayout
from services.ai_service import AIService
from services.ai_providers import PROVIDERS, audio_available, audio_hint, configuration, validate_base_url
from services.credentials import CredentialVault
from ui.async_job import AsyncJob


class AISettingsWidget(QWidget):
    def __init__(self, settings, parent=None, vault=None):
        super().__init__(parent)
        self.settings, self.injected_vault, self.job = settings, vault, None
        self.current_provider = None
        self.edits = {}
        layout = QFormLayout(self)
        notice = QLabel('IA facultative · choisissez un service en ligne ou un serveur local. Les services en ligne peuvent facturer les appels.')
        notice.setWordWrap(True); layout.addRow(notice)
        self.enabled = QCheckBox('Autoriser les envois au fournisseur IA sélectionné')
        self.enabled.setChecked(settings.get('ai_enabled', False))
        self.enabled.toggled.connect(lambda value: settings.set('ai_enabled', value))
        layout.addRow(self.enabled)
        self.provider = QComboBox()
        for key, preset in PROVIDERS.items():
            self.provider.addItem(preset.name, key)
        self.provider.setCurrentIndex(max(0, self.provider.findData(settings.get('ai_provider', 'openai'))))
        layout.addRow('Fournisseur', self.provider)
        self.base_url = QLineEdit(); layout.addRow('Adresse de l’API', self.base_url)
        self.text_model = QLineEdit(); self.audio_model = QLineEdit()
        layout.addRow('Modèle texte', self.text_model); layout.addRow('Modèle vocal', self.audio_model)
        self.hint = QLabel(); self.hint.setWordWrap(True); layout.addRow(self.hint)
        self.key = QLineEdit(); self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText('Nouvelle clé · le champ reste vide après enregistrement')
        layout.addRow('Clé API', self.key)
        controls = QHBoxLayout()
        for title, action in [('Enregistrer la configuration', self.save), ('Supprimer la clé', self.remove), ('Tester la connexion', self.test)]:
            button = QPushButton(title); button.clicked.connect(action); controls.addWidget(button)
        layout.addRow(controls)
        self.status = QLabel(); self.status.setWordWrap(True); layout.addRow(self.status)
        self.provider.currentIndexChanged.connect(self.select_provider)
        self.base_url.editingFinished.connect(self.key_state)
        self.select_provider()

    def values(self):
        return dict(base_url=self.base_url.text().strip(), text_model=self.text_model.text().strip(),
                    audio_model=self.audio_model.text().strip())

    def select_provider(self):
        if self.current_provider:
            self.edits[self.current_provider] = self.values()
        self.current_provider = self.provider.currentData()
        preset = PROVIDERS[self.current_provider]
        values = self.edits.get(self.current_provider, configuration(self.settings, self.current_provider))
        self.base_url.setText(values['base_url']); self.text_model.setText(values['text_model'])
        self.audio_model.setText(values['audio_model']); self.key.clear()
        self.audio_model.setEnabled(bool(preset.audio_model) or self.current_provider == 'custom')
        self.audio_model.setPlaceholderText('DeepSeek ASR intégré · aucun modèle à choisir' if preset.audio_mode == 'deepseek_asr' else
            ('Facultatif : serveur compatible audio/transcriptions' if self.current_provider == 'custom' else
                (preset.audio_model or 'Transcription indisponible')))
        hints = []
        if preset.local:
            hints.append('Clé facultative. Démarrez le serveur et indiquez le nom exact d’un modèle installé. Une adresse distante enverra les données à ce serveur.')
        if self.current_provider == 'qwen':
            hints.append('Utilisez l’adresse de votre espace Alibaba Cloud et de sa région (remplacez WORKSPACE_ID).')
        if audio_hint(self.current_provider):
            hints.append(audio_hint(self.current_provider))
        if not audio_available(self.current_provider, values):
            hints.append('Utilisez une phrase saisie pour préparer la fiche. Aucun envoi audio à un autre fournisseur.')
        self.hint.setText(' '.join(hints))
        self.key_state()

    def selected_vault(self):
        if self.injected_vault is not None:
            return self.injected_vault
        base_url = validate_base_url(self.base_url.text().strip())
        preset = PROVIDERS[self.current_provider]
        return CredentialVault(self.current_provider, None if base_url == preset.base_url else base_url)

    def key_state(self):
        try:
            has_key = self.selected_vault().get()
            self.status.setText('Clé présente dans le coffre Windows pour ce fournisseur et cette adresse.' if has_key else
                ('Clé facultative pour ce serveur.' if PROVIDERS[self.current_provider].local else 'Aucune clé enregistrée pour ce fournisseur.'))
        except (ValueError, RuntimeError) as error:
            self.status.setText(str(error))

    def save(self):
        if self.job and self.job.isRunning():
            return False
        try:
            selected = self.current_provider
            values = self.values()
            values['base_url'] = validate_base_url(values['base_url'])
            profiles = dict(self.settings.get('ai_provider_configs', {}))
            profiles[selected] = values
            probe = type('Configuration', (), {'get': lambda _, name, default=None: {
                'ai_provider': selected, 'ai_provider_configs': profiles}.get(name, default)})()
            service = AIService(probe)
            service.model('ai_text_model', '')
            if service.supports_audio() and service.provider.audio_mode != 'deepseek_asr':
                service.model('ai_audio_model', '')
            if self.key.text():
                self.selected_vault().set(self.key.text().strip())
                self.key.clear()
            self.settings.set('ai_provider_configs', profiles)
            self.settings.set('ai_provider', selected)
            self.edits[selected] = values
            self.key_state()
            return True
        except (ValueError, RuntimeError) as error:
            self.status.setText(str(error))
            return False

    def remove(self):
        try:
            self.selected_vault().delete(); self.key.clear(); self.enabled.setChecked(False); self.key_state()
        except (ValueError, RuntimeError) as error:
            self.status.setText(str(error))

    def test(self):
        if self.job and self.job.isRunning():
            return
        if not self.save(): return
        self.status.setText('Vérification en cours…')
        self.provider.setEnabled(False); self.base_url.setEnabled(False)
        self.job = AsyncJob(AIService(self.settings, self.selected_vault()).test_connection, self)
        self.job.result_ready.connect(self.status.setText)
        self.job.failed.connect(self.status.setText)
        self.job.finished.connect(self.job.deleteLater)
        self.job.finished.connect(self.finished)
        self.job.start()

    def finished(self):
        self.job = None
        self.provider.setEnabled(True); self.base_url.setEnabled(True)
