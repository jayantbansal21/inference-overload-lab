import subprocess

import pytest

from lab import run, server
from lab.env import LabError, SetupError


def test_parse_mounts_rejects_a_value_without_a_colon(tmp_path):
    with pytest.raises(SetupError, match="HOST_PATH:CONTAINER_PATH"):
        run.parse_mounts(["no-colon"])


def test_parse_mounts_rejects_a_missing_host_file(tmp_path):
    with pytest.raises(SetupError, match="does not exist"):
        run.parse_mounts([f"{tmp_path}/missing.py:/app/x.py"])


def test_parse_mounts_returns_pairs(tmp_path):
    host = tmp_path / "m.py"
    host.write_text("")
    assert run.parse_mounts([f"{host}:/app/m.py"]) == [(str(host), "/app/m.py")]


def test_container_alive_passes_for_a_running_container():
    state = {"Running": True, "OOMKilled": False, "ExitCode": 0}
    assert run.container_alive(state, "").outcome == "pass"


def test_container_alive_fails_with_logs_when_the_container_died():
    state = {"Running": False, "OOMKilled": True, "ExitCode": 137}
    check = run.container_alive(state, "last line")
    assert check.outcome == "fail"
    assert "OOMKilled" in check.evidence and "137" in check.evidence
    assert "last line" in check.evidence


def test_container_alive_fails_when_the_container_is_gone():
    assert run.container_alive(None, "").outcome == "fail"


def test_docker_missing_is_a_setup_error(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("docker")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(SetupError, match="docker"):
        server._docker("version")


def test_setup_error_is_a_lab_error():
    assert issubclass(SetupError, LabError)
