"""Tests for core.github_client — read-only GitHub client (mocked transport)."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.github_client import (
    EnvTokenProvider,
    GitCredentialManagerProvider,
    GitHubAuthError,
    GitHubClient,
    GitHubInvalidResponseError,
    GitHubNetworkError,
    GitHubNotFoundError,
    GitHubPermissionError,
    GitHubRateLimitError,
    GitHubServerError,
    HttpResponse,
    StaticTokenProvider,
    urllib_transport,
)

SECRET_TOKEN = "ghp_TOKENSECRET_12345"


def make_transport(responses, recorded):
    """Return a transport that replays canned responses and records requests."""
    queue = list(responses)

    def transport(request, timeout):
        recorded.append({"method": request.get_method(), "url": request.full_url, "headers": dict(request.header_items())})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return transport


def ok(payload, headers=None):
    return HttpResponse(status=200, headers=headers or {}, body=json.dumps(payload).encode())


def err(status, body=b'{"message":"err"}', headers=None):
    return HttpResponse(status=status, headers=headers or {}, body=body)


class TestReadOnlyBoundary(unittest.TestCase):
    def test_client_has_no_write_methods(self):
        client = GitHubClient("marwana201", "MarwanaOS", transport=lambda r, t: ok({}))
        for forbidden in ("create_release", "upload_asset", "publish", "delete_release", "create_tag", "edit_release", "post", "patch", "put", "delete"):
            self.assertFalse(hasattr(client, forbidden), f"client exposes forbidden method {forbidden}")

    def test_every_request_is_get(self):
        recorded = []
        payloads = [ok({"id": 1}), ok({"ref": "refs/tags/v1"}), ok({"tag_name": "v1"}), ok([]), ok({}), ok({"resources": {}})]
        client = GitHubClient(
            "marwana201", "MarwanaOS",
            transport=make_transport(payloads, recorded),
            max_retries=0,
        )
        client.get_repository()
        client.get_ref("tags/v1.0.0-beta.5")
        client.get_release_by_tag("v1.0.0-beta.5")
        client.list_release_assets(123)
        client.get_release(123)
        client.get_rate_limit_status()
        self.assertTrue(recorded)
        for call in recorded:
            self.assertEqual(call["method"], "GET", call["url"])


class TestReadOperations(unittest.TestCase):
    def test_get_repository(self):
        recorded = []
        client = GitHubClient("marwana201", "MarwanaOS", transport=make_transport([ok({"full_name": "marwana201/MarwanaOS"})], recorded))
        data = client.get_repository()
        self.assertEqual(data["full_name"], "marwana201/MarwanaOS")
        self.assertIn("/repos/marwana201/MarwanaOS", recorded[0]["url"])

    def test_tag_exists_true_and_false(self):
        recorded = []
        client = GitHubClient("o", "r", transport=make_transport([ok({"ref": "refs/tags/v1"}), err(404)], recorded), max_retries=0)
        self.assertTrue(client.tag_exists("v1"))
        self.assertFalse(client.tag_exists("v404"))

    def test_release_exists_and_get_by_tag(self):
        recorded = []
        client = GitHubClient(
            "o", "r",
            transport=make_transport([ok({"id": 7, "draft": False}), err(404)], recorded),
            max_retries=0,
        )
        self.assertTrue(client.release_exists("v1"))
        self.assertFalse(client.release_exists("v404"))
        self.assertIn("/releases/tags/v1", recorded[0]["url"])

    def test_get_release_by_tag_returns_metadata(self):
        recorded = []
        client = GitHubClient("o", "r", transport=make_transport([ok({"id": 9, "tag_name": "v1", "draft": True})], recorded))
        release = client.get_release_by_tag("v1")
        self.assertEqual(release["id"], 9)
        self.assertTrue(release["draft"])

    def test_list_release_assets(self):
        recorded = []
        assets = [{"name": "a.zip", "size": 10}, {"name": "b.exe", "size": 20}]
        client = GitHubClient("o", "r", transport=make_transport([ok(assets)], recorded))
        result = client.list_release_assets(42)
        self.assertEqual(len(result), 2)
        self.assertIn("/releases/42/assets", recorded[0]["url"])

    def test_rate_limit_status(self):
        recorded = []
        client = GitHubClient("o", "r", transport=make_transport([ok({"resources": {"core": {"remaining": 60}}})], recorded))
        data = client.get_rate_limit_status()
        self.assertEqual(data["resources"]["core"]["remaining"], 60)


class TestErrorMapping(unittest.TestCase):
    def client_for(self, response):
        return GitHubClient("o", "r", transport=make_transport([response], []), max_retries=0)

    def test_401_auth_error(self):
        with self.assertRaises(GitHubAuthError):
            self.client_for(err(401)).get_repository()

    def test_403_permission_error(self):
        with self.assertRaises(GitHubPermissionError):
            self.client_for(err(403, headers={"x-ratelimit-remaining": "5000"})).get_repository()

    def test_403_rate_limit(self):
        with self.assertRaises(GitHubRateLimitError):
            self.client_for(err(403, headers={"x-ratelimit-remaining": "0", "retry-after": "30"})).get_repository()

    def test_404_not_found(self):
        with self.assertRaises(GitHubNotFoundError):
            self.client_for(err(404)).get_repository()

    def test_422_unprocessable(self):
        from core.github_client import GitHubUnprocessableError
        with self.assertRaises(GitHubUnprocessableError):
            self.client_for(err(422)).get_repository()

    def test_429_rate_limit(self):
        with self.assertRaises(GitHubRateLimitError):
            self.client_for(err(429, headers={"retry-after": "5"})).get_repository()

    def test_500_server_error(self):
        with self.assertRaises(GitHubServerError):
            self.client_for(err(500)).get_repository()

    def test_network_error(self):
        client = GitHubClient("o", "r", transport=make_transport([GitHubNetworkError("boom")], []), max_retries=0)
        with self.assertRaises(GitHubNetworkError):
            client.get_repository()

    def test_malformed_json(self):
        with self.assertRaises(GitHubInvalidResponseError):
            self.client_for(HttpResponse(status=200, headers={}, body=b"not-json{")).get_repository()

    def test_retry_on_server_error_then_success(self):
        recorded = []
        client = GitHubClient(
            "o", "r",
            transport=make_transport([err(503), ok({"ok": True})], recorded),
            max_retries=1, sleep=lambda s: None,
        )
        data = client.get_repository()
        self.assertTrue(data["ok"])
        self.assertEqual(len(recorded), 2)


class TestAuthAndRedaction(unittest.TestCase):
    def test_token_sent_as_bearer(self):
        recorded = []
        client = GitHubClient("o", "r", auth=StaticTokenProvider(SECRET_TOKEN), transport=make_transport([ok({})], recorded))
        client.get_repository()
        auth_header = recorded[0]["headers"].get("Authorization") or recorded[0]["headers"].get("authorization")
        self.assertEqual(auth_header, f"Bearer {SECRET_TOKEN}")

    def test_anonymous_when_no_credentials(self):
        recorded = []
        client = GitHubClient("o", "r", auth=None, transport=make_transport([ok({})], recorded))
        client.get_repository()
        headers = {k.lower(): v for k, v in recorded[0]["headers"].items()}
        self.assertNotIn("authorization", headers)
        self.assertFalse(client.is_authenticated())

    def test_token_never_in_error_messages(self):
        client = GitHubClient("o", "r", auth=StaticTokenProvider(SECRET_TOKEN), transport=make_transport([err(401)], []), max_retries=0)
        try:
            client.get_repository()
            self.fail("expected GitHubAuthError")
        except GitHubAuthError as exc:
            self.assertNotIn(SECRET_TOKEN, str(exc))

    def test_env_token_provider(self):
        import os
        provider = EnvTokenProvider("MARWANAOS_TEST_TOKEN_XYZ")
        os.environ.pop("MARWANAOS_TEST_TOKEN_XYZ", None)
        self.assertIsNone(provider.get_token())
        os.environ["MARWANAOS_TEST_TOKEN_XYZ"] = "tok123"
        try:
            self.assertEqual(provider.get_token(), "tok123")
        finally:
            os.environ.pop("MARWANAOS_TEST_TOKEN_XYZ", None)

    def test_git_credential_provider_parses_password(self):
        provider = GitCredentialManagerProvider()
        fake = mock.Mock(returncode=0, stdout="protocol=https\nhost=github.com\nusername=u\npassword=credtok\n\n", stderr="")
        with mock.patch("subprocess.run", return_value=fake):
            self.assertEqual(provider.get_token(), "credtok")

    def test_git_credential_provider_failure_is_anonymous(self):
        provider = GitCredentialManagerProvider()
        with mock.patch("subprocess.run", side_effect=OSError("no git")):
            self.assertIsNone(provider.get_token())
        provider2 = GitCredentialManagerProvider()
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=1, stdout="", stderr="")):
            self.assertIsNone(provider2.get_token())


if __name__ == "__main__":
    unittest.main()
