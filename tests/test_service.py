import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import client
from service import admin

TEXT = "The quick brown fox jumps over the lazy dog."

class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["WM_STATE_DIR"] = self.tmp + "/state"
        tokens = admin.init()
        admin.configure(requests=5)
        self.submitter = tokens["submitter1"]
        self.auditor = tokens["auditor1"]

    def tearDown(self):
        shutil.rmtree(self.tmp)
        del os.environ["WM_STATE_DIR"]

    def test_invalid_token_rejected(self):
        self.assertEqual(client.detect("made-up", TEXT)["error"], "invalid_credentials")

    def test_roles(self):
        self.assertEqual(client.read_logs(self.submitter)["error"], "forbidden")
        self.assertTrue(client.read_logs(self.auditor)["ok"])

    def test_binary_mode_hides_score_in_response_and_log(self):
        admin.configure(mode="binary")
        self.assertNotIn("green_fraction", client.detect(self.submitter, TEXT))
        self.assertNotIn("green_fraction", json.dumps(client.read_logs(self.auditor)))

    def test_log_fields_and_no_text(self):
        client.detect(self.submitter, TEXT)
        entry = client.read_logs(self.auditor)["entries"][0]
        self.assertEqual(set(entry), {"time", "account", "action", "outcome", "rate_limit"})
        self.assertNotIn("fox", json.dumps(entry))

    def test_rate_limit_survives_client_restart(self):
        # every call starts a new service process, like a restarted client
        for i in range(5):
            self.assertTrue(client.detect(self.submitter, TEXT)["ok"])
        self.assertEqual(client.detect(self.submitter, TEXT)["error"], "rate_limited")

    def test_client_imports_nothing_secret(self):
        for line in (ROOT / "client.py").read_text().splitlines():
            if line.startswith("import") or line.startswith("from"):
                for name in ["detector", "service", "evaluate", "key"]:
                    self.assertNotIn(name, line)


if __name__ == "__main__":
    unittest.main()
