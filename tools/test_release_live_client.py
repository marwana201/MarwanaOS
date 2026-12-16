"""WP-RELEASE-CENTER-LIVE-READINESS-01 — live adapter + credential audits.

All HTTP is a scripted fake transport — NO real network. Covers:
endpoint allowlist, auth header, request shapes, error mapping
(401/403/404/422 vs RemoteResultUnknown), manifest publish idempotency,
contents-path restriction, and credential expiry/scope handling.
"""

import base64
import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_credentials import (
    ChainedCredentialProvider, CredentialScope, EnvironmentWriteCredentialProvider,
    MemoryCredentialProvider, publication_credential_provider)
from core.release_execution import ExecutionMode, LiveCapability
from core.release_live_client import GitHubReleaseWriteClient, _HttpResponse
from core.release_publication_client import (
    PublicationClientError, RemoteResultUnknown, validate_api_path)

REPO = "marwana201/MarwanaOS"


class FakeTransport:
    """Scripted HTTP transport. Records requests, returns queued responses."""

    def __init__(self, responses=None, exc=None):
        self.responses = list(responses or [])
        self.exc = exc
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        if self.exc is not None:
            raise self.exc
        if not self.responses:
            return _HttpResponse(200, {}, b"{}")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, dict) or isinstance(item, (list, str, bytes)):
            status, body = 200, item
        elif isinstance(item, tuple):
            status, body = item
        else:
            status, body = item, b"{}"
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        return _HttpResponse(status, {}, body)


def make_client(transport=None, token="tok-" + "x" * 30):
    cap = LiveCapability("cap-" + "y" * 30)
    cap_token = "cap-" + "y" * 30
    return GitHubReleaseWriteClient(
        REPO, capability=cap, token=cap_token,
        authorize_live=lambda: True, transport=transport or FakeTransport())


class TestConstructionGuards(unittest.TestCase):
    def test_requires_capability_token(self):
        cap = LiveCapability("cap-" + "y" * 30)
        with self.assertRaises(PublicationClientError):
            GitHubReleaseWriteClient(REPO, capability=cap, token="wrong",
                                     authorize_live=lambda: True,
                                     transport=FakeTransport())

    def test_requires_authorize_live(self):
        cap = LiveCapability("cap-" + "y" * 30)
        tok = "cap-" + "y" * 30
        with self.assertRaises(PublicationClientError):
            GitHubReleaseWriteClient(REPO, capability=cap, token=tok,
                                     authorize_live=lambda: False,
                                     transport=FakeTransport())
        with self.assertRaises(PublicationClientError):
            GitHubReleaseWriteClient(REPO, capability=cap, token=tok,
                                     authorize_live=None,
                                     transport=FakeTransport())

    def test_invalid_repository_rejected(self):
        cap = LiveCapability("cap-" + "y" * 30)
        with self.assertRaises(PublicationClientError):
            GitHubReleaseWriteClient("not-a-repo", capability=cap,
                                     token="cap-" + "y" * 30,
                                     authorize_live=lambda: True,
                                     transport=FakeTransport())


class TestEndpointAllowlist(unittest.TestCase):
    def test_release_paths_allowed(self):
        for path in ("/repos/marwana201/MarwanaOS/releases",
                     "/repos/marwana201/MarwanaOS/releases/123",
                     "/repos/marwana201/MarwanaOS/releases/123/assets",
                     "/repos/marwana201/MarwanaOS/releases/assets/45",
                     "/repos/marwana201/MarwanaOS/releases/tags/v1.0.0",
                     "/repos/marwana201/MarwanaOS/commits/abc1234"):
            validate_api_path(path, repository=REPO)  # must not raise

    def test_arbitrary_paths_rejected(self):
        for path in ("/repos/marwana201/MarwanaOS/issues",
                     "/repos/marwana201/OtherRepo/releases",
                     "/user",
                     "/repos/marwana201/MarwanaOS/contents/secret.txt",
                     "https://evil.example.com/x"):
            with self.assertRaises(PublicationClientError, msg=path):
                validate_api_path(path, repository=REPO)

    def test_client_rejects_foreign_repo_path(self):
        client = make_client()
        with self.assertRaises(PublicationClientError):
            client._request("GET", "/repos/other/repo/releases")


class TestRequestShapes(unittest.TestCase):
    def test_create_draft_release_shape(self):
        t = FakeTransport([{"id": 42, "tag_name": "v1.0.0",
                            "target_commitish": "abc", "draft": True,
                            "published_at": None, "assets": []}])
        client = make_client(t)
        result = client.create_draft_release({
            "tag": "v1.0.0", "target_commitish": "abc123",
            "name": "MarwanaOS 1.0.0", "body": "notes",
            "repository": REPO})
        req = t.requests[0]
        self.assertEqual(req.get_method(), "POST")
        self.assertTrue(req.full_url.endswith("/releases"))
        payload = json.loads(req.data.decode())
        self.assertEqual(payload["tag_name"], "v1.0.0")
        self.assertTrue(payload["draft"])
        self.assertEqual(result["release_id"], "42")
        # auth header present, token never in URL
        self.assertIn("Authorization", req.headers)
        self.assertNotIn("tok-", req.full_url)

    def test_upload_asset_sends_bytes_and_name(self):
        t = FakeTransport([{"id": 7, "size": 4}])
        client = make_client(t)
        result = client.upload_asset("42", {"name": "app.zip",
                                            "content": b"data"})
        req = t.requests[0]
        self.assertIn("name=app.zip", req.full_url)
        self.assertEqual(req.data, b"data")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(result["asset_id"], "7")

    def test_publish_release_patches_draft_false(self):
        t = FakeTransport([{"id": 42, "draft": False,
                            "published_at": "2026-01-01T00:00:00Z",
                            "assets": []}])
        client = make_client(t)
        client.publish_release("42")
        req = t.requests[0]
        self.assertEqual(req.get_method(), "PATCH")
        self.assertIn("/releases/42", req.full_url)
        self.assertEqual(json.loads(req.data.decode())["draft"], False)


class TestManifestPublish(unittest.TestCase):
    MANIFEST = {"version": "1.0.0", "channel": "stable",
                "assets": [{"filename": "a.zip", "sha256": "x" * 64,
                            "url": "https://x/a.zip", "architecture": "x64"}],
                "signature": "ab" * 64}

    def _contents_body(self, content: str, sha="blobsha"):
        return {"type": "file", "sha": sha,
                "content": base64.b64encode(content.encode()).decode()}

    def test_publish_manifest_creates_file(self):
        t = FakeTransport([
            (404, {}),                                   # GET contents -> absent
            {"content": {"sha": "newsha"}},          # PUT contents
        ])
        client = make_client(t)
        result = client.publish_manifest(dict(self.MANIFEST))
        put = t.requests[1]
        self.assertEqual(put.get_method(), "PUT")
        self.assertIn("/contents/updater_manifest.json", put.full_url)
        payload = json.loads(put.data.decode())
        self.assertIn("branch", payload)
        self.assertNotIn("sha", payload)  # create, not update
        self.assertTrue(result["url"].endswith("updater_manifest.json"))

    def test_publish_manifest_updates_with_sha(self):
        existing = json.dumps({"version": "1.0.0-beta.5"}) + "\n"
        t = FakeTransport([
            (200, self._contents_body(existing, "oldsha")),
            {"content": {"sha": "newsha"}},
        ])
        client = make_client(t)
        client.publish_manifest(dict(self.MANIFEST))
        payload = json.loads(t.requests[1].data.decode())
        self.assertEqual(payload["sha"], "oldsha")

    def test_publish_manifest_idempotent_when_unchanged(self):
        body = json.dumps(self.MANIFEST, indent=2,
                          ensure_ascii=False) + "\n"
        t = FakeTransport([(200, self._contents_body(body))])
        client = make_client(t)
        result = client.publish_manifest(dict(self.MANIFEST))
        self.assertTrue(result.get("unchanged"))
        self.assertEqual(len(t.requests), 1)  # GET only, no PUT

    def test_get_manifest_decodes_base64(self):
        body = json.dumps(self.MANIFEST)
        t = FakeTransport([(200, self._contents_body(body))])
        client = make_client(t)
        manifest = client.get_manifest()
        self.assertEqual(manifest["version"], "1.0.0")
        self.assertEqual(manifest["signature"], "ab" * 64)

    def test_contents_path_outside_manifest_rejected(self):
        client = make_client()
        with self.assertRaises(PublicationClientError):
            client._request("GET", "/repos/marwana201/MarwanaOS/contents/other.json")


class TestErrorMapping(unittest.TestCase):
    def test_401_is_definitive_failure(self):
        t = FakeTransport([(401, {})])
        client = make_client(t)
        with self.assertRaises(PublicationClientError) as ctx:
            client.get_release("1")
        self.assertNotIsInstance(ctx.exception, RemoteResultUnknown)
        self.assertNotIn("tok-", str(ctx.exception))
        self.assertNotIn("cap-", str(ctx.exception))

    def test_403_permission_denied(self):
        t = FakeTransport([(403, {})])
        client = make_client(t)
        with self.assertRaises(PublicationClientError):
            client.publish_release("1")

    def test_404_not_found(self):
        t = FakeTransport([(404, {})])
        client = make_client(t)
        with self.assertRaises(PublicationClientError):
            client.get_release("999")

    def test_timeout_on_write_is_unknown_not_failure(self):
        t = FakeTransport(exc=RemoteResultUnknown("timeout"))
        client = make_client(t)
        with self.assertRaises(RemoteResultUnknown):
            client.publish_release("1")

    def test_500_on_write_is_unknown(self):
        t = FakeTransport([(500, {})])
        client = make_client(t)
        with self.assertRaises(RemoteResultUnknown):
            client.upload_asset("1", {"name": "a", "content": b"x"})

    def test_422_on_write_is_definitive(self):
        t = FakeTransport([(422, {})])
        client = make_client(t)
        with self.assertRaises(PublicationClientError) as ctx:
            client.create_draft_release({"tag": "v1.0.0"})
        self.assertNotIsInstance(ctx.exception, RemoteResultUnknown)

    def test_token_never_in_error_messages(self):
        t = FakeTransport([(401, {})])
        client = make_client(t)
        try:
            client.get_release("1")
        except PublicationClientError as exc:
            self.assertNotIn("cap-", str(exc))
            self.assertNotIn("Bearer", str(exc))


class TestDownloadAsset(unittest.TestCase):
    def test_download_asset_bytes(self):
        t = FakeTransport([(200, b"\x00\x01binary")])
        client = make_client(t)
        data = client.download_asset({"asset_id": "55"})
        self.assertEqual(data, b"\x00\x01binary")
        req = t.requests[0]
        self.assertIn("releases/assets/55", req.full_url)
        self.assertEqual(req.headers.get("Accept"), "application/octet-stream")

    def test_download_asset_rejects_bad_id(self):
        client = make_client()
        with self.assertRaises(PublicationClientError):
            client.download_asset({"asset_id": "../../etc"})


class TestCredentialChain(unittest.TestCase):
    def test_env_provider_reads_token(self):
        import os
        old = os.environ.get("MARWANAOS_GITHUB_TOKEN")
        os.environ["MARWANAOS_GITHUB_TOKEN"] = "pat-abc"
        try:
            p = EnvironmentWriteCredentialProvider()
            grant = p.acquire(CredentialScope.UPLOAD_ASSETS)
            self.assertIsNotNone(grant)
            self.assertEqual(grant.use(), "pat-abc")
            self.assertTrue(p.status()["available"])
        finally:
            if old is None:
                del os.environ["MARWANAOS_GITHUB_TOKEN"]
            else:
                os.environ["MARWANAOS_GITHUB_TOKEN"] = old

    def test_expired_grant_refused(self):
        p = MemoryCredentialProvider(token="t", expires_in=-10)
        grant = p.acquire(CredentialScope.UPLOAD_ASSETS)
        with self.assertRaises(Exception):
            grant.use()

    def test_chained_status_aggregates_available(self):
        chain = ChainedCredentialProvider([
            EnvironmentWriteCredentialProvider(env_vars=("NO_SUCH_VAR_XYZ",)),
            MemoryCredentialProvider(token="t")])
        self.assertTrue(chain.status()["available"])
        grant = chain.acquire(CredentialScope.PUBLISH_RELEASE)
        self.assertIsNotNone(grant)

    def test_default_publication_provider_status_shape(self):
        status = publication_credential_provider().status()
        self.assertIn("available", status)
        self.assertIn("providers", status)


if __name__ == "__main__":
    unittest.main()
