import json
from urllib.request import Request, urlopen

from core.math_animation_preview_client import MathAnimationPreviewClient
from core.math_animation_studio import blank_animation_spec


def test_client_starts_standalone_page_and_full_command_chain():
    client = MathAnimationPreviewClient()
    url = client.start_preview(open_window=False)
    assert "token=" in url and client.get_status()["started"]
    page = urlopen(url, timeout=2).read().decode()
    module = urlopen(url.split("?")[0] + "src/math/animationPreviewApp.js", timeout=2).read().decode()
    assert "main.js" not in page and "CanvasAnimationRenderer" in module
    client.initialize_animation(blank_animation_spec())
    client.update_animation(blank_animation_spec())
    client.set_parameter("unused", 1)  # protocol validation is deferred to runtime
    client.play(); client.pause(); client.stop(); client.seek(100); client.set_speed(1)
    token = client.host.session.token
    request = Request(client.host.url + "__preview_poll", headers={"X-Preview-Token": token})
    commands = json.loads(urlopen(request, timeout=2).read())["commands"]
    assert len(commands) == 8
    for command in commands:
        ack = {"token": token, "command": "ack", "id": command["id"], "ok": True}
        req = Request(client.host.url + "__preview_command", data=json.dumps(ack).encode(), headers={"Content-Type":"application/json"}, method="POST")
        assert json.loads(urlopen(req, timeout=2).read())["ok"]
    client.dispose()
    assert not client.get_status()["started"]
