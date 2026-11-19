"""Executable entrypoint smoke tests; network access remains loopback-only."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_launcher_version_without_configuration():
    run = subprocess.run([sys.executable, str(ROOT / "start_tandm.py"), "--version"],
                         cwd=ROOT, capture_output=True, text=True, timeout=12, check=False)
    assert run.returncode == 0, run.stderr
    assert "0.1.0-alpha.2" in run.stdout


def test_launcher_self_test_with_isolated_database(tmp_path):
    env = os.environ.copy()
    env["LOCALAPPDATA"] = str(tmp_path / "isolated-appdata")
    run = subprocess.run([sys.executable, str(ROOT / "start_tandm.py"), "--self-test"],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=30, check=False)
    assert run.returncode == 0, run.stderr
    assert "SELF-TEST PASS" in run.stdout
    assert not (tmp_path / "isolated-appdata").exists(), "Self-test must not alter app database"


def test_launcher_refuses_privileged_or_invalid_port():
    run = subprocess.run([sys.executable, str(ROOT / "start_tandm.py"), "--port", "0"],
                         cwd=ROOT, capture_output=True, text=True, timeout=12, check=False)
    assert run.returncode != 0
    assert "between 1024 and 65535" in run.stderr