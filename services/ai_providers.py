"""Configuration des API compatibles OpenAI, distantes ou locales."""
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    text_model: str
    audio_model: str = ''
    local: bool = False
    structured: bool = False
    audio_mode: str = 'multipart'
    audio_formats: tuple = ('.wav', '.mp3', '.m4a', '.mp4', '.webm', '.ogg', '.flac')
    audio_limit_mb: int = 20


PROVIDERS = {
    'openai': Provider('OpenAI', 'https://api.openai.com/v1', 'gpt-4.1-mini', 'gpt-transcribe', structured=True),
    'gemini': Provider('Google Gemini', 'https://generativelanguage.googleapis.com/v1beta/openai',
        'gemini-2.5-flash', 'gemini-2.5-flash', audio_mode='chat_audio', audio_formats=('.wav', '.mp3'), audio_limit_mb=14),
    'deepseek': Provider('DeepSeek', 'https://api.deepseek.com', 'deepseek-chat',
        audio_mode='deepseek_asr', audio_formats=('.wav', '.ogg'), audio_limit_mb=8),
    'qwen': Provider('Qwen (Alibaba Cloud)', 'https://WORKSPACE_ID.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1', 'qwen-plus'),
    'mistral': Provider('Mistral', 'https://api.mistral.ai/v1', 'mistral-small-latest'),
    'groq': Provider('Groq', 'https://api.groq.com/openai/v1', 'llama-3.3-70b-versatile', 'whisper-large-v3-turbo'),
    'openrouter': Provider('OpenRouter', 'https://openrouter.ai/api/v1', 'qwen/qwen3-32b'),
    'ollama': Provider('Ollama (local)', 'http://localhost:11434/v1', 'qwen3:8b', local=True, structured=True),
    'lmstudio': Provider('LM Studio (local)', 'http://localhost:1234/v1', 'local-model', local=True, structured=True),
    'custom': Provider('Autre API compatible OpenAI', '', '', local=True),
}


def provider_id(settings):
    value = settings.get('ai_provider', 'openai')
    if value not in PROVIDERS:
        raise ValueError('Fournisseur IA inconnu')
    return value


def configuration(settings, provider=None):
    selected = provider or provider_id(settings)
    preset = PROVIDERS[selected]
    profiles = settings.get('ai_provider_configs', {})
    profile = profiles.get(selected, {})
    # Les anciennes configurations et clés OpenAI restent utilisables.
    legacy = selected == 'openai'
    return {
        'base_url': profile.get('base_url', preset.base_url),
        'text_model': profile.get('text_model', settings.get('ai_text_model', preset.text_model) if legacy else preset.text_model),
        'audio_model': ((profile.get('audio_model') or preset.audio_model) if selected == 'gemini' else
            profile.get('audio_model', settings.get('ai_audio_model', preset.audio_model) if legacy else preset.audio_model)),
    }


def audio_available(selected, config):
    preset = PROVIDERS[selected]
    return preset.audio_mode == 'deepseek_asr' or (bool(config['audio_model']) and
        (bool(preset.audio_model) or selected == 'custom'))


def audio_hint(selected):
    if selected == 'gemini':
        return 'Transcription Gemini avec la même clé API. WAV ou MP3, 14 Mo maximum.'
    if selected == 'deepseek':
        return 'Transcription DeepSeek ASR avec la même clé API, sans modèle à choisir. WAV PCM 16 bits ou Ogg Opus, 8 Mo et 120 secondes maximum.'
    return ''


def validate_base_url(value):
    try:
        parsed = urlsplit(value)
        parsed.port  # Vérifier aussi le format et la plage du port.
    except (ValueError, TypeError):
        raise ValueError('Adresse API invalide') from None
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or any(ch.isspace() for ch in value)):
        raise ValueError('Adresse API invalide : utilisez une URL HTTP(S) sans clé ni paramètres')
    if parsed.scheme == 'http' and parsed.hostname not in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('Utilisez HTTPS pour un serveur distant, ou HTTP sur localhost')
    return value.rstrip('/')
