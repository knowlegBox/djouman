from services.settings_service import SettingsService


def test_settings_support_relative_filename_and_atomic_failure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = SettingsService("settings.json")
    original = settings.config_path.read_bytes()
    def fail(*args):
        raise OSError("Écriture interrompue")
    monkeypatch.setattr("utils.atomic_json.os.replace", fail)
    assert not settings.save_settings({"theme": "light"})
    assert settings.config_path.read_bytes() == original
