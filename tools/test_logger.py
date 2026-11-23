"""Unit tests for the MarwanaOS Central Logging Service."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.logger as logger_module
from core.logger import get_logger, init_logging


class TestLogger(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.log_file = Path(self.temp_dir.name) / "test_marwana.log"
        logger_module._initialized = False
        logger_module._loggers.clear()
        logger_module.MAIN_LOG_FILE = self.log_file
        logger_module.LOG_DIR = Path(self.temp_dir.name)
        # Clear existing handlers from root MarwanaOS logger
        root = logger_module.logging.getLogger("MarwanaOS")
        for h in list(root.handlers):
            h.close()
            root.removeHandler(h)
        init_logging()

    def tearDown(self):
        # Remove handlers to release file lock on Windows
        root = logger_module.logging.getLogger("MarwanaOS")
        for h in list(root.handlers):
            h.close()
            root.removeHandler(h)
        self.temp_dir.cleanup()

    def test_logger_creation_and_hierarchy(self):
        logger = get_logger("TestModule")
        self.assertEqual(logger.name, "MarwanaOS.TestModule")
        self.assertIs(get_logger("TestModule"), logger)

    def test_log_output_written_to_file(self):
        logger = get_logger("Storage")
        logger.info("Verification message 12345")

        # Flush handlers
        for h in logger_module.logging.getLogger("MarwanaOS").handlers:
            h.flush()

        self.assertTrue(self.log_file.exists())
        content = self.log_file.read_text(encoding="utf-8")
        self.assertIn("Verification message 12345", content)
        self.assertIn("[INFO   ]", content)
        self.assertIn("[Storage]", content)

    def test_exception_logging(self):
        logger = get_logger("CrashTest")
        try:
            raise ValueError("Deliberate test error")
        except ValueError:
            logger.exception("An exception occurred")

        for h in logger_module.logging.getLogger("MarwanaOS").handlers:
            h.flush()

        content = self.log_file.read_text(encoding="utf-8")
        self.assertIn("Deliberate test error", content)
        self.assertIn("Traceback", content)


if __name__ == "__main__":
    unittest.main()
