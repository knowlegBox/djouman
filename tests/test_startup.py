import os
from pathlib import Path
import subprocess
import sys


def test_full_application_bootstrap_and_normal_exit(tmp_path):
    environment = dict(os.environ, DJOUMAN_DATA_DIR=str(tmp_path),
                       QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    main = Path(__file__).resolve().parents[1] / "main.py"
    result = subprocess.run([sys.executable, str(main), "--smoke-test"],
                            env=environment, capture_output=True, timeout=45)
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    assert (tmp_path / "todo.db").exists()
