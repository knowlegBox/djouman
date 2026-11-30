"""Vérifie le routage réel des requêtes sans dépendre de services payants."""
import json
from types import SimpleNamespace
import pytest
from services.ai_providers import PROVIDERS, configuration, validate_base_url
from services.ai_service import AIService
from services.credentials import CredentialVault
from services.settings_service import SettingsService
from tests.test_organizer import Response, draft


def settings(provider, **config):
    data = {'ai_provider': provider, 'ai_enabled': True, 'ai_provider_configs': {provider: config}}
    return SimpleNamespace(get=lambda key, default=None: data.get(key, default))


@pytest.mark.parametrize('provider', list(PROVIDERS))
def test_each_provider_extracts_valid_draft(provider):
    config = {'base_url': 'http://localhost:9000/v1', 'text_model': 'org/model:latest'} if provider == 'custom' else {}
    selected = settings(provider, **config)
    def transport(request, timeout):
        assert request.full_url == configuration(selected)['base_url'] + '/chat/completions'
        payload = json.loads(request.data)
        assert payload['model'] == configuration(selected)['text_model']
        assert payload['response_format']['type'] == ('json_schema' if PROVIDERS[provider].structured else 'json_object')
        if PROVIDERS[provider].local:
            assert not request.has_header('Authorization')
        else:
            assert request.get_header('Authorization') == 'Bearer provider-secret'
        return Response({'choices': [{'message': {'content': json.dumps(draft())}}]})
    vault = SimpleNamespace(get=lambda: None if PROVIDERS[provider].local else 'provider-secret')
    result = AIService(selected, vault, transport).extract('Appeler demain', [], 'personal')
    assert result['title'] == 'Pharmacie'


@pytest.mark.parametrize('provider', ['qwen', 'ollama', 'lmstudio', 'openrouter'])
def test_unavailable_audio_never_sends_file(provider, tmp_path):
    def transport(*args, **kwargs): pytest.fail('Aucun envoi audio')
    service = AIService(settings(provider), SimpleNamespace(get=lambda: None), transport)
    with pytest.raises(ValueError, match='transcription'):
        service.transcribe(tmp_path / 'missing.wav')


@pytest.mark.parametrize('provider', ['gemini', 'deepseek', 'qwen'])
def test_remote_requires_its_own_key(provider):
    def transport(*args, **kwargs): pytest.fail('Aucun appel sans clé')
    with pytest.raises(ValueError, match='clé API'):
        AIService(settings(provider), SimpleNamespace(get=lambda: None), transport).test_connection()


@pytest.mark.parametrize('url', ['file:///tmp/model', 'http://example.com/v1', 'https://user:secret@example.com',
    'https://example.com?api_key=secret', 'http://localhost:wrong/v1', 'https://example.com/#key', 'https://exam ple.com'])
def test_invalid_api_urls(url):
    with pytest.raises(ValueError): validate_base_url(url)


def test_keys_are_scoped_and_openai_target_is_preserved():
    import hashlib
    from config.settings import DATA_DIR
    assert CredentialVault().target == 'Djouman/OpenAI/' + hashlib.sha256(str(DATA_DIR).encode()).hexdigest()[:16]
    targets = {CredentialVault(provider).target for provider in PROVIDERS}
    assert len(targets) == len(PROVIDERS)
    assert CredentialVault('custom', 'https://one.example/v1').target != CredentialVault('custom', 'https://two.example/v1').target


def test_provider_configs_are_isolated_and_preserved(qapp, tmp_path):
    from ui.widgets.ai_settings import AISettingsWidget
    store = SettingsService(tmp_path / 'settings.json')
    store.set('ai_text_model', 'legacy-openai')
    vault = SimpleNamespace(get=lambda: None)
    widget = AISettingsWidget(store, vault=vault)
    assert widget.text_model.text() == 'legacy-openai'
    widget.provider.setCurrentIndex(widget.provider.findData('ollama'))
    assert widget.text_model.text() == 'qwen3:8b'
    widget.text_model.setText('my/qwen:4b')
    assert widget.save()
    widget.provider.setCurrentIndex(widget.provider.findData('gemini'))
    widget.text_model.setText('my-gemini')
    assert widget.save()
    widget.provider.setCurrentIndex(widget.provider.findData('ollama'))
    assert widget.text_model.text() == 'my/qwen:4b'
    assert widget.save()
    assert AIService(store, vault).model('ai_text_model', '') == 'my/qwen:4b'
    reloaded = SettingsService(store.config_path)
    assert configuration(reloaded, 'gemini')['text_model'] == 'my-gemini'
    assert configuration(reloaded, 'openai')['text_model'] == 'legacy-openai'
    widget.close()


def test_local_connection_uses_completion_not_model_path():
    def transport(request, timeout):
        assert request.full_url == 'http://localhost:11434/v1/chat/completions'
        assert json.loads(request.data)['model'] == 'qwen3:8b'
        return Response({'choices': [{'message': {'content': 'OK'}}]})
    assert 'vérifiée' in AIService(settings('ollama'), SimpleNamespace(get=lambda: None), transport).test_connection()
