"""Transcription native Gemini et DeepSeek, sans appels payants."""
import base64
import io
import json
import wave
from types import SimpleNamespace
import pytest
from services.ai_providers import PROVIDERS, configuration
from services.ai_service import AIService
from services.settings_service import SettingsService
from tests.test_ai_providers import settings
from tests.test_organizer import Response


def wav_bytes(seconds=1, rate=16000, width=2):
    data = io.BytesIO()
    with wave.open(data, 'wb') as stream:
        stream.setnchannels(1); stream.setsampwidth(width); stream.setframerate(rate)
        stream.writeframes(b'\0' * (seconds * rate * width))
    return data.getvalue()


@pytest.mark.parametrize('suffix', ['.wav', '.mp3'])
def test_gemini_sends_audio_to_its_chat_endpoint(tmp_path, suffix):
    audio = tmp_path / ('recording' + suffix); audio.write_bytes(wav_bytes() if suffix == '.wav' else b'mp3-data')
    def transport(request, timeout):
        assert request.full_url == PROVIDERS['gemini'].base_url + '/chat/completions'
        assert request.get_header('Authorization') == 'Bearer gemini-secret'
        body = json.loads(request.data)
        assert body['model'] == 'gemini-audio-choice'
        part = body['messages'][0]['content'][1]
        assert part['type'] == 'input_audio'
        assert part['input_audio']['format'] == suffix[1:]
        assert base64.b64decode(part['input_audio']['data']) == audio.read_bytes()
        assert 'response_format' not in body
        return Response({'choices': [{'finish_reason': 'stop', 'message': {'content': ' Appeler le médecin. '}}]})
    service = AIService(settings('gemini', audio_model='gemini-audio-choice'), SimpleNamespace(get=lambda: 'gemini-secret'), transport)
    assert service.transcribe(audio) == 'Appeler le médecin.'


@pytest.mark.parametrize('base_url', ['https://api.deepseek.com', 'https://api.deepseek.com/v1'])
def test_deepseek_sends_only_file_to_native_asr(tmp_path, base_url):
    audio = tmp_path / 'recording.wav'; audio.write_bytes(wav_bytes())
    def transport(request, timeout):
        assert request.full_url == 'https://api.deepseek.com/v1/tools/asr'
        assert request.get_header('Authorization') == 'Bearer deepseek-secret'
        assert request.get_header('Content-type').startswith('multipart/form-data; boundary=')
        assert b'name="file"' in request.data
        assert audio.read_bytes() in request.data
        assert b'name="model"' not in request.data
        assert b'name="language"' not in request.data
        return Response({'request_id': 'test', 'text': 'Acheter du pain.', 'duration_ms': 1000})
    assert AIService(settings('deepseek', base_url=base_url), SimpleNamespace(get=lambda: 'deepseek-secret'), transport).transcribe(audio) == 'Acheter du pain.'


@pytest.mark.parametrize('provider', ['gemini', 'deepseek'])
def test_audio_respects_consent_and_own_key(tmp_path, provider):
    audio = tmp_path / 'recording.wav'; audio.write_bytes(wav_bytes())
    def transport(*args, **kwargs): pytest.fail('Aucun appel autorisé')
    service = AIService(settings(provider), SimpleNamespace(get=lambda: None), transport)
    with pytest.raises(ValueError, match='clé API'): service.transcribe(audio)
    service = AIService(SimpleNamespace(get=lambda key, default=None: {'ai_provider': provider, 'ai_enabled': False}.get(key, default)),
        SimpleNamespace(get=lambda: 'secret'), transport)
    with pytest.raises(ValueError, match='Activez'): service.transcribe(audio)


@pytest.mark.parametrize('provider,body', [
    ('gemini', {}), ('gemini', {'choices': []}), ('gemini', {'choices': [{'message': {'content': None}}]}),
    ('gemini', {'choices': [{'finish_reason': 'length', 'message': {'content': 'Texte incomplet'}}]}),
    ('deepseek', {'text': ''}), ('deepseek', []), ('deepseek', {'error': 'unavailable'})])
def test_invalid_or_partial_transcripts_are_rejected(tmp_path, provider, body):
    audio = tmp_path / 'recording.wav'; audio.write_bytes(wav_bytes())
    service = AIService(settings(provider), SimpleNamespace(get=lambda: 'secret'), lambda *args, **kwargs: Response(body))
    with pytest.raises(ValueError): service.transcribe(audio)


@pytest.mark.parametrize('provider,suffix,size', [('deepseek', '.wav', 8), ('gemini', '.wav', 14)])
def test_audio_size_limit_prevents_upload(tmp_path, provider, suffix, size):
    audio = tmp_path / ('large' + suffix)
    with audio.open('wb') as stream: stream.truncate(size * 1024 * 1024 + 1)
    def transport(*args, **kwargs): pytest.fail('Fichier trop gros envoyé')
    with pytest.raises(ValueError, match='Mo'):
        AIService(settings(provider), SimpleNamespace(get=lambda: 'secret'), transport).transcribe(audio)


@pytest.mark.parametrize('suffix,content', [('.mp3', b'mp3'), ('.wav', b'bad-wav'), ('.wav', wav_bytes(width=1)),
    ('.wav', wav_bytes(seconds=121)), ('.ogg', b'OggS vorbis audio')])
def test_deepseek_rejects_incompatible_audio_before_upload(tmp_path, suffix, content):
    audio = tmp_path / ('bad' + suffix); audio.write_bytes(content)
    def transport(*args, **kwargs): pytest.fail('Audio incompatible envoyé')
    with pytest.raises(ValueError):
        AIService(settings('deepseek'), SimpleNamespace(get=lambda: 'secret'), transport).transcribe(audio)


def test_deepseek_accepts_ogg_opus(tmp_path):
    audio = tmp_path / 'recording.ogg'; audio.write_bytes(b'OggS' + b'\0' * 24 + b'OpusHead')
    service = AIService(settings('deepseek'), SimpleNamespace(get=lambda: 'secret'),
        lambda *args, **kwargs: Response({'text': 'Bonjour'}))
    assert service.transcribe(audio) == 'Bonjour'


def test_saved_gemini_configuration_gains_audio_support(qapp, tmp_path):
    from ui.widgets.ai_settings import AISettingsWidget
    store = SettingsService(tmp_path / 'settings.json')
    store.set('ai_provider', 'gemini')
    store.set('ai_provider_configs', {'gemini': {'audio_model': '', 'text_model': 'my-text-model'}})
    assert configuration(store)['audio_model'] == 'gemini-2.5-flash'
    vault = SimpleNamespace(get=lambda: None)
    widget = AISettingsWidget(store, vault=vault)
    assert widget.audio_model.isEnabled()
    assert widget.audio_model.text() == 'gemini-2.5-flash'
    assert 'Transcription indisponible' not in widget.hint.text()
    assert widget.save()
    widget.provider.setCurrentIndex(widget.provider.findData('deepseek'))
    assert not widget.audio_model.isEnabled()
    assert 'ASR' in widget.audio_model.placeholderText()
    assert 'sans modèle' in widget.hint.text()
    assert widget.save()
    assert AIService(store, vault).supports_audio()
    widget.close()


@pytest.mark.parametrize('provider', ['gemini', 'deepseek'])
def test_capture_enables_microphone_and_transcription(qapp, db, provider):
    from services import ProjectService, TaskService
    from ui.capture_dialog import CaptureDialog
    dialog = CaptureDialog(TaskService(db), ProjectService(db), settings(provider), 'personal')
    assert dialog.record_button.isEnabled()
    assert dialog.transcribe_button.isEnabled()
    assert dialog.import_button.isEnabled()
    dialog.ready()
    assert dialog.transcribe_button.isEnabled()
    dialog.close()
