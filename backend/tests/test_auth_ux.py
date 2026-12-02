"""Authentication UX — central browser sign-in page (Phase: Auth UX).

The canonical browser login destination is ``GET /login``; connected
pages redirect there with a validated internal ``?next=`` target.
"""

from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


def test_login_page_served(client):
    r = client.get("/login")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    body = r.text
    assert "MarwanaOS" in body
    assert "/api/v1/auth/login" in body


def test_login_page_validates_next_client_side():
    html = (STATIC / "login.html").read_text(encoding="utf-8")
    # Safe-return rules must be present: internal paths only.
    assert "safeNext" in html
    assert 'startsWith("/")' in html
    assert 'startsWith("//")' in html
    # No credentials in URLs — token stays in web storage.
    assert "localStorage" in html
    assert "access_token" in html


def test_workspaces_page_redirects_to_central_login():
    html = (STATIC / "workspaces.html").read_text(encoding="utf-8")
    assert '/login?next=/w' in html
    # Shared token key across connected pages.
    assert 'localStorage.getItem("mws_token")' in html
