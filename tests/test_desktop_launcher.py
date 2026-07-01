import socket

import pytest

import desktop_launcher


def test_bundle_root_points_to_project_in_development() -> None:
    assert (desktop_launcher.bundle_root() / "app" / "ui" / "streamlit_app.py").exists()


def test_choose_port_uses_configured_value(monkeypatch) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setenv("NEWSROOM_PORT", str(port))
    assert desktop_launcher.choose_port() == port


def test_choose_port_rejects_invalid_environment(monkeypatch) -> None:
    monkeypatch.setenv("NEWSROOM_PORT", "not-a-port")
    with pytest.raises(ValueError, match="integer"):
        desktop_launcher.choose_port()
