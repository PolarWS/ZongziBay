import hashlib
import tarfile
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from fastapi import HTTPException
from requests import ConnectionError

from app.api.v1 import system
from app.core.update_state import UPDATE_DIR_ENV, UpdateState, confirm_running_update
from app.services import update_service as updater

UPDATES_URL = "/api/v1/system/updates"
ASSET_NAME = "zongzibay_amd64.tar.gz"
ASSET_URL = "https://example.com/zongzibay_amd64.tar.gz"


@pytest.fixture
def service(monkeypatch, tmp_path):
    monkeypatch.setenv(UPDATE_DIR_ENV, str(tmp_path))
    monkeypatch.setattr(updater, "get_version", lambda: "1.1.0")
    monkeypatch.setattr(updater.platform, "machine", lambda: "x86_64")
    return updater.UpdateService()


def release_bundle(version):
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as bundle:
        for path in ("zongzibay", "zongzibay/web", "zongzibay/web/.output"):
            directory = tarfile.TarInfo(path)
            directory.type = tarfile.DIRTYPE
            bundle.addfile(directory)
        files = {
            "VERSION": f"{version}\n".encode(),
            "requirements.txt": b"",
            "entrypoint.sh": b"#!/bin/sh\n",
            "app/main.py": b"",
            "sql/main.sql": b"",
            "web/.output/public/index.html": b"<html></html>",
        }
        for name, content in files.items():
            member = tarfile.TarInfo(f"zongzibay/{name}")
            member.size = len(content)
            bundle.addfile(member, BytesIO(content))
    return output.getvalue()


def test_release_versions_compare_numerically_and_stable_is_newer():
    versions = ["1.1.0-rc.2", "1.1.0-rc.10", "1.1.0", "1.2.0-beta.1"]
    assert sorted(reversed(versions), key=updater.version_key) == versions


@pytest.mark.parametrize(
    "running_version, expected_phase",
    [("1.2.0", "idle"), ("1.1.0", "restarting")],
)
def test_status_after_restart(service, tmp_path, monkeypatch, running_version, expected_phase):
    state = UpdateState(active_slot="release-b", target_version="1.2.0", phase="restarting")
    state.write(tmp_path)
    monkeypatch.setattr(updater, "get_version", lambda: running_version)
    monkeypatch.setattr(service, "releases", Mock(side_effect=ConnectionError))

    assert service.status()["phase"] == "restarting"
    confirm_running_update(running_version)
    result = service.status()

    assert result["current_version"] == running_version
    assert result["latest_version"] is None
    assert result["phase"] == expected_phase
    assert UpdateState.read(tmp_path).phase == expected_phase


def test_status_selects_release_for_current_architecture(service, monkeypatch):
    monkeypatch.setattr(service, "releases", lambda: [
        {"tag_name": "v1.3.0", "assets": [{"name": "zongzibay_arm64.tar.gz"}]},
        {"tag_name": "v1.2.0", "assets": [{"name": ASSET_NAME}]},
    ])

    assert service.status()["latest_version"] == "1.2.0"


def test_start_reports_unsupported_platform_before_opening_update_dir(service, monkeypatch):
    monkeypatch.setattr(updater, "fcntl", None)
    get_directory = Mock()
    monkeypatch.setattr(updater, "update_directory", get_directory)

    with pytest.raises(HTTPException) as error:
        service.start()

    assert error.value.status_code == 400
    get_directory.assert_not_called()


@pytest.mark.parametrize(
    "bundle_version, valid_checksum, expected_phase",
    [
        pytest.param("1.2.0", True, "restarting", id="valid"),
        pytest.param("1.2.0", False, "error", id="checksum-mismatch"),
        pytest.param("1.2.1", True, "error", id="version-mismatch"),
    ],
)
def test_update_only_activates_verified_release(
    service, tmp_path, monkeypatch, bundle_version, valid_checksum, expected_phase
):
    active_version = tmp_path / "release-a" / "VERSION"
    active_version.parent.mkdir()
    active_version.write_text("1.1.0", encoding="utf-8")
    UpdateState(active_slot="release-a", phase="downloading").write(tmp_path)
    archive = release_bundle(bundle_version)
    checksum = hashlib.sha256(archive if valid_checksum else b"other bundle").hexdigest()
    release = {
        "tag_name": "v1.2.0",
        "assets": [{
            "name": ASSET_NAME,
            "browser_download_url": ASSET_URL,
            "size": len(archive),
            "digest": f"sha256:{checksum}",
        }],
    }
    monkeypatch.setattr(service, "releases", lambda: [release])
    response = MagicMock()
    response.__enter__.return_value = response
    response.iter_content.return_value = iter([archive[:32], archive[32:]])
    download = Mock(return_value=response)
    monkeypatch.setattr(updater.requests, "get", download)
    monkeypatch.setattr(updater, "fcntl", SimpleNamespace(flock=Mock(), LOCK_EX=2))
    restart = Mock()
    monkeypatch.setattr(updater.threading, "Timer", restart)

    service.run(tmp_path)

    state = UpdateState.read(tmp_path)
    assert state.phase == expected_phase
    assert state.target_version == "1.2.0"
    assert state.downloaded_bytes == state.total_bytes == len(archive)
    assert active_version.read_text(encoding="utf-8") == "1.1.0"
    assert not list(tmp_path.glob(".release-*"))
    download.assert_called_once_with(ASSET_URL, stream=True, timeout=(15, 90))

    new_slot = tmp_path / "release-b"
    if expected_phase == "restarting":
        assert state.active_slot == "release-b"
        assert state.previous_slot == "release-a"
        assert (new_slot / "VERSION").read_text(encoding="utf-8").strip() == "1.2.0"
        assert (new_slot / "web/.output/public/index.html").read_bytes() == b"<html></html>"
        restart.return_value.start.assert_called_once()
    else:
        assert state.active_slot == "release-a"
        assert not new_slot.exists()
        restart.assert_not_called()


@pytest.mark.parametrize("method, operation", [("GET", "status"), ("POST", "start")])
def test_update_api_requires_authentication(client, monkeypatch, method, operation):
    service_method = Mock()
    monkeypatch.setattr(system.update_service, operation, service_method)

    assert client.request(method, UPDATES_URL).json()["code"] == 40100
    service_method.assert_not_called()


@pytest.mark.parametrize(
    "scope, method, operation, expected_code",
    [
        ("read", "GET", "status", 200),
        ("read", "POST", "start", 40100),
        ("search", "POST", "start", 40100),
        ("download", "POST", "start", 200),
    ],
)
def test_update_api_token_scope(client, token, monkeypatch, scope, method, operation, expected_code):
    service_method = Mock(return_value={"phase": "idle"})
    monkeypatch.setattr(system.update_service, operation, service_method)
    created = client.post(
        "/api/v1/api-tokens",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "update scope test", "scopes": scope},
    ).json()
    assert created["code"] == 200
    client.cookies.clear()

    result = client.request(
        method, UPDATES_URL, headers={"Authorization": f"Bearer {created['data']['token']}"}
    ).json()

    assert result["code"] == expected_code
    if expected_code == 200:
        assert result["data"] == {"phase": "idle"}
        service_method.assert_called_once_with()
    else:
        service_method.assert_not_called()
