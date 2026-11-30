from concurrent.futures import ThreadPoolExecutor
import pytest
from services.json_storage import JsonStorageService


def test_invalid_json_is_never_replaced(tmp_path):
    storage = JsonStorageService(tmp_path)
    storage.djouman_dir.mkdir()
    storage.file_path.write_text('{"tasks": [', encoding="utf-8")
    original = storage.file_path.read_bytes()
    with pytest.raises(ValueError):
        storage.write_data({"tasks": []})
    assert storage.file_path.read_bytes() == original


def test_replace_failure_preserves_original_and_cleans_temp(tmp_path, monkeypatch):
    storage = JsonStorageService(tmp_path)
    storage.write_data({"tasks": [{"title": "Conserver"}]})
    original = storage.file_path.read_bytes()
    def fail(*args):
        raise OSError("Disque indisponible")
    monkeypatch.setattr("services.json_storage.os.replace", fail)
    with pytest.raises(OSError):
        with storage.transaction() as data:
            data["tasks"].clear()
    assert storage.file_path.read_bytes() == original
    assert not list(storage.djouman_dir.glob("*.tmp"))


def test_external_edit_is_detected(tmp_path):
    storage = JsonStorageService(tmp_path)
    storage.ensure_file_exists()
    with pytest.raises(RuntimeError):
        with storage.transaction() as data:
            data["tasks"].append({"title": "Local"})
            storage.file_path.write_text('{"tasks": [{"title": "Externe"}]}', encoding="utf-8")
    assert storage.read_data()["tasks"][0]["title"] == "Externe"


def test_concurrent_transactions_do_not_lose_updates(tmp_path):
    storage = JsonStorageService(tmp_path)
    storage.write_data({"tasks": [], "counter": 0})
    def increment(_):
        with JsonStorageService(tmp_path).transaction() as data:
            data["counter"] += 1
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(increment, range(12)))
    assert storage.read_data()["counter"] == 12


def test_legacy_files_are_preserved_when_both_exist(tmp_path):
    storage = JsonStorageService(tmp_path)
    storage.ensure_file_exists()
    legacy = tmp_path / ".djouman.json"
    legacy.write_text('{"tasks": [{"title": "Ancien"}]}')
    JsonStorageService(tmp_path)
    assert legacy.exists()
