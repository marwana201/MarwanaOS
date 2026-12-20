"""Tests for core.release_inventory_gate — canonical 16-app gate."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core import app_status
from core.release_inventory_gate import (
    CLASS_BETA,
    CLASS_IN_DEVELOPMENT,
    CLASS_UNCLASSIFIED,
    DISTRIBUTION_GITHUB,
    DISTRIBUTION_STORE,
    classify_app,
    evaluate_inventory,
    store_gate_summary,
)

CANONICAL = sorted(app_status.STABLE_APPS)


class TestCanonicalSet(unittest.TestCase):
    def test_stable_count_is_16(self):
        self.assertEqual(len(app_status.STABLE_APPS), 16)

    def test_marwanai_is_beta(self):
        self.assertEqual(app_status.status_for("MarwanAI"), "beta")

    def test_connected_suite_in_development(self):
        for name in ("Connected", "Chat", "Workspaces", "My Account",
                     "Notifications", "MarwanaOS Share"):
            self.assertEqual(app_status.status_for(name), "in_development", name)


class TestClassify(unittest.TestCase):
    def test_stable_beta_dev_unclassified(self):
        self.assertEqual(classify_app("Calculator"), "stable")
        self.assertEqual(classify_app("MarwanAI"), CLASS_BETA)
        self.assertEqual(classify_app("Connected"), CLASS_IN_DEVELOPMENT)
        self.assertEqual(classify_app("NotARealApp"), CLASS_UNCLASSIFIED)
        # beta-default registry apps are NOT canonical beta → unclassified
        self.assertEqual(classify_app("GeoGebra Studio"), CLASS_UNCLASSIFIED)
        self.assertEqual(classify_app("Owner Console"), CLASS_UNCLASSIFIED)


class TestStoreGate(unittest.TestCase):
    def test_exact_canonical_passes(self):
        report = evaluate_inventory(CANONICAL, distribution=DISTRIBUTION_STORE)
        self.assertTrue(report.ok)
        self.assertEqual(report.verdict, "PASS")

    def test_missing_stable_fails(self):
        report = evaluate_inventory(CANONICAL[:-1], distribution=DISTRIBUTION_STORE)
        kinds = {v.kind for v in report.violations}
        self.assertIn("missing_stable", kinds)
        self.assertFalse(report.ok)

    def test_unexpected_app_fails(self):
        report = evaluate_inventory(CANONICAL + ["Some New App"],
                                    distribution=DISTRIBUTION_STORE)
        kinds = {v.kind for v in report.violations}
        self.assertIn("unclassified", kinds)
        self.assertFalse(report.ok)

    def test_beta_app_rejected_for_store(self):
        report = evaluate_inventory(CANONICAL + ["MarwanAI"],
                                    distribution=DISTRIBUTION_STORE)
        kinds = {v.kind for v in report.violations}
        self.assertIn("beta_included", kinds)

    def test_dev_app_rejected_for_store(self):
        report = evaluate_inventory(CANONICAL + ["Connected"],
                                    distribution=DISTRIBUTION_STORE)
        kinds = {v.kind for v in report.violations}
        self.assertIn("dev_included", kinds)

    def test_duplicate_rejected(self):
        report = evaluate_inventory(CANONICAL + ["Calculator"],
                                    distribution=DISTRIBUTION_STORE)
        kinds = {v.kind for v in report.violations}
        self.assertIn("duplicate", kinds)

    def test_verified_mismatch_fails(self):
        verified = [n for n in CANONICAL if n != "Calculator"]
        report = evaluate_inventory(CANONICAL, distribution=DISTRIBUTION_STORE,
                                    verified=verified)
        kinds = {v.kind for v in report.violations}
        self.assertIn("unexpected", kinds)


class TestGithubBetaGate(unittest.TestCase):
    def test_beta_allowed_when_declared(self):
        report = evaluate_inventory(
            CANONICAL + ["MarwanAI"], distribution=DISTRIBUTION_GITHUB,
            allow_beta=True)
        self.assertTrue(report.ok)

    def test_beta_rejected_without_flag(self):
        report = evaluate_inventory(
            CANONICAL + ["MarwanAI"], distribution=DISTRIBUTION_GITHUB,
            allow_beta=False)
        self.assertFalse(report.ok)

    def test_dev_still_rejected_on_github(self):
        report = evaluate_inventory(
            CANONICAL + ["Chat"], distribution=DISTRIBUTION_GITHUB,
            allow_beta=True)
        kinds = {v.kind for v in report.violations}
        self.assertIn("dev_included", kinds)


class TestSummary(unittest.TestCase):
    def test_summary_shape(self):
        report = evaluate_inventory(CANONICAL, distribution=DISTRIBUTION_STORE)
        summary = store_gate_summary(report)
        self.assertEqual(summary["gate"], "APPLICATION_INVENTORY_GATE")
        self.assertEqual(summary["verdict"], "PASS")
        self.assertEqual(summary["canonical_count"], 16)


if __name__ == "__main__":
    unittest.main()
