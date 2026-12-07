"""WP-Connected-6 — hosting config + Supabase storage adapter tests."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "backend"))


class ConfigTests(unittest.TestCase):
    def test_defaults_preserve_local_dev(self):
        from app.config import Settings
        st = Settings(_env_file=None)
        self.assertTrue(st.database_url.startswith("sqlite"))
        self.assertEqual(st.share_storage_backend, "local")
        self.assertEqual(st.share_storage_dir, "./data/share_storage")

    def test_supabase_settings_env_names(self):
        from app.config import Settings
        st = Settings(
            _env_file=None,
            supabase_url="https://x.supabase.co",
            supabase_service_key="svc",
            share_storage_backend="supabase",
            share_storage_bucket="bkt",
            database_url="postgresql+psycopg://u:p@h/db")
        self.assertTrue(st.supabase_configured())
        self.assertFalse(st.database_url.startswith("sqlite"))

    def test_production_warnings(self):
        from app.config import Settings
        st = Settings(_env_file=None)
        warns = st.production_warnings()
        # dev-default secret -> production-like -> sqlite warning
        self.assertTrue(any("DATABASE_URL" in w for w in warns))
        st2 = Settings(_env_file=None, dev_mode=True,
                          jwt_secret='x'*40)
        self.assertEqual(st2.production_warnings(), [])

    def test_storage_backend_switch(self):
        from services import share_storage as ss
        calls = {}
        class FakeSup:
            def __init__(self, *a): calls["sup"] = a
        class FakeLocal:
            def __init__(self, *a): calls["loc"] = a
        with patch.object(ss, "SupabaseShareStorage", FakeSup), \
             patch.object(ss, "LocalShareStorage", FakeLocal), \
             patch("app.config.get_settings") as gs:
            st = MagicMock()
            st.share_storage_backend = "supabase"
            st.supabase_url = "https://x.supabase.co"
            st.supabase_service_key = "k"
            st.share_storage_bucket = "b"
            st.share_storage_dir = "/tmp/x"
            gs.return_value = st
            ss.set_storage(None)
            ss.get_storage()
            self.assertIn("sup", calls)
            ss.set_storage(None)
            st.share_storage_backend = "local"
            ss.get_storage()
            self.assertIn("loc", calls)
        ss.set_storage(None)


@unittest.skipUnless(
    __import__("importlib").util.find_spec("httpx"),
    "httpx not installed")
class SupabaseStorageTests(unittest.TestCase):
    def _storage(self):
        from services.share_storage import SupabaseShareStorage
        return SupabaseShareStorage(
            "https://x.supabase.co", "svc-key", "bucket")

    def test_missing_config_raises(self):
        from services.share_storage import (
            SupabaseShareStorage, StorageError)
        for args in [("", "k", "b"), ("https://x", "", "b"),
                     ("https://x", "k", "")]:
            with self.assertRaises(StorageError):
                SupabaseShareStorage(*args)

    def test_key_validation_reused(self):
        from services.share_storage import (
            SupabaseShareStorage, StorageError)
        st = self._storage()
        with self.assertRaises(StorageError):
            st._url("../escape")
        self.assertIn("doc1/v2.mwb", st._url("doc1/v2.mwb"))

    def test_put_get_exists_delete(self):
        st = self._storage()
        resp = MagicMock()
        resp.status_code = 200
        resp.content = b"data"
        st._client = MagicMock()
        st._client.post.return_value = resp
        st._client.get.return_value = resp
        st._client.head.return_value = resp
        st._client.delete.return_value = resp
        st.put("d1/v1.mwb", b"hello")
        st._client.post.assert_called_once()
        args, kwargs = st._client.post.call_args
        self.assertIn("x-upsert", kwargs["headers"])
        self.assertEqual(st.get("d1/v1.mwb"), b"data")
        self.assertTrue(st.exists("d1/v1.mwb"))
        st.delete("d1/v1.mwb")
        st._client.delete.assert_called_once()

    def test_get_missing_raises_storage_error(self):
        st = self._storage()
        resp = MagicMock(); resp.status_code = 404
        st._client = MagicMock()
        st._client.get.return_value = resp
        from services.share_storage import StorageError
        with self.assertRaises(StorageError):
            st.get("d1/v1.mwb")

    def test_provider_error_is_storage_error(self):
        st = self._storage()
        st._client = MagicMock()
        st._client.post.side_effect = RuntimeError("boom")
        from services.share_storage import StorageError
        with self.assertRaises(StorageError):
            st.put("d1/v1.mwb", b"x")


if __name__ == "__main__":
    unittest.main()


class RenderReadinessTests(unittest.TestCase):
    def test_production_dockerfile_exists_and_safe(self):
        df = (ROOT / "backend/Dockerfile.render").read_text(
            encoding="utf-8")
        self.assertIn("${PORT:-8000}", df)
        self.assertIn("--host 0.0.0.0", df)
        self.assertIn("MARWANA_DEV_MODE=false", df)
        self.assertIn("MARWANA_REGISTRATION_ENABLED=false", df)
        self.assertNotIn("alembic upgrade head &&", df)  # no auto-migrate in CMD
        self.assertNotIn("sqlite:///", df)        # no sqlite default
        self.assertNotIn("dev-only-insecure", df)  # no secret baked
        self.assertIn("USER marwana", df)         # non-root

    def test_dev_dockerfile_unchanged(self):
        df = (ROOT / "backend/Dockerfile").read_text(encoding="utf-8")
        self.assertIn("MARWANA_DEV_MODE=true", df)  # dev stays dev

    def test_postgres_engine_uses_pooler_safe_args(self):
        sys.path.append(str(ROOT / "backend"))
        try:
            import app.db as adb
        except ImportError:
            self.skipTest("backend deps not installed")
        captured = {}
        import sqlalchemy
        real_create = sqlalchemy.create_engine
        def fake_create(url, **kw):
            captured["url"] = url
            captured["kw"] = kw
            return MagicMock()
        with patch.object(adb, "create_engine", fake_create), \
             patch.object(adb, "get_settings") as gs:
            st = MagicMock()
            st.database_url = ("postgresql+psycopg://u:p@"
                               "aws-0-eu-west-1.pooler.supabase.com:6543/db")
            st.database_pool_size = 5
            st.database_max_overflow = 10
            gs.return_value = st
            adb._make_engine()
        kw = captured["kw"]
        self.assertEqual(kw["connect_args"]["prepare_threshold"], None)
        self.assertEqual(kw["pool_size"], 5)
        self.assertTrue(kw["pool_pre_ping"])

    def test_sqlite_engine_unchanged(self):
        sys.path.append(str(ROOT / "backend"))
        try:
            import app.db as adb
        except ImportError:
            self.skipTest("backend deps not installed")
        captured = {}
        import sqlalchemy
        def fake_create(url, **kw):
            captured.update(kw)
            return MagicMock()
        with patch.object(adb, "create_engine", fake_create), \
             patch.object(adb, "get_settings") as gs:
            st = MagicMock()
            st.database_url = "sqlite:///./x.db"
            gs.return_value = st
            adb._make_engine()
        self.assertIn("check_same_thread",
                      captured.get("connect_args", {}))
        self.assertNotIn("prepare_threshold",
                         captured.get("connect_args", {}))


if __name__ == "__main__":
    unittest.main()
