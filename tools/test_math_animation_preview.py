import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pytest

from apps.math_animation_preview import MAX_BYTES, PreviewHost
from core.math_animation_studio import blank_animation_spec


@pytest.fixture
def host():
    value = PreviewHost().start()
    yield value
    value.dispose()


def post(host, body):
    req = Request(host.url + "__preview_command", data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"}, method="POST")
    return json.loads(urlopen(req, timeout=2).read())


def poll(host, token=""):
    req = Request(host.url + "__preview_poll", headers={"X-Preview-Token": token})
    return json.loads(urlopen(req, timeout=2).read())


def command(host, name="play", payload=None):
    return post(host, {"token": host.session.token, "command": name, "payload": payload or {}})


def test_loopback_unique_sessions_and_tokens(host):
    other = PreviewHost().start()
    try:
        assert host.server.server_address[0] == "127.0.0.1"
        assert host.server.server_port != other.server.server_port
        assert host.session.token != other.session.token
    finally:
        other.dispose()


def test_polling_tokens_delivery_repeat_and_ack(host):
    assert not poll(host)["ok"]
    assert not poll(host, "wrong")["ok"]
    first, second = command(host), command(host, "pause")
    assert first["id"] != second["id"]
    delivered = poll(host, host.session.token)["commands"]
    assert {item["id"] for item in delivered} == {first["id"], second["id"]}
    assert poll(host, host.session.token)["commands"] == delivered
    assert post(host, {"command": "ack", "token": host.session.token, "id": first["id"]})["status"] == "acknowledged"
    assert post(host, {"command": "ack", "token": host.session.token, "id": first["id"], "ok": False})["status"] == "acknowledged"
    assert [x["id"] for x in poll(host, host.session.token)["commands"]] == [second["id"]]


def test_validation_limits_isolation_and_dispose(host):
    assert not post(host, {"token": host.session.token, "command": "unknown"})["ok"]
    assert not command(host, "initialize_preview", {"spec": {}})["ok"]
    good = command(host, "initialize_preview", {"spec": blank_animation_spec()})
    assert good["ok"]
    other = PreviewHost().start()
    try:
        assert not poll(other, host.session.token)["ok"]
        assert not post(other, {"token": other.session.token, "command": "ack", "id": good["id"]})["ok"]
    finally:
        other.dispose()
    with pytest.raises(HTTPError) as too_large:
        post(host, {"token": host.session.token, "command": "play", "payload": {"x": "z" * MAX_BYTES}})
    assert too_large.value.code == 413
    endpoint, token = host.url, host.session.token
    host.dispose()
    with pytest.raises(URLError):
        urlopen(Request(endpoint + "__preview_poll", headers={"X-Preview-Token": token}), timeout=2)
