import json
import os
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec


@unittest.skipUnless(find_spec("arcloom_sessions"), "Install the sessions extra")
class SessionCliTests(unittest.TestCase):
    def test_new_process_reuses_order_and_idempotent_request(self):
        with tempfile.TemporaryDirectory() as folder:
            def send(request, request_id, owner):
                proc = subprocess.run(
                    [sys.executable, "-m", "arcloom_cli", request, "--session", "desk",
                     "--user-id", owner, "--request-id", request_id],
                    cwd=folder, capture_output=True, encoding="utf8", timeout=30,
                    env=dict(os.environ, PYTHONUTF8="1"),
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout)

            first = send("Where is ORD-1001?", "one", "alice")
            second = send("What about that order?", "two", "alice")
            self.assertEqual((first["turn"], second["turn"]), (1, 2))
            self.assertNotEqual(first["run_id"], second["run_id"])
            self.assertEqual(second["tool_calls"], 1)
            self.assertIn("ORD-1001", second["answer"])
            self.assertEqual(send("What about that order?", "two", "alice"), second)
            self.assertEqual(send("What about that order?", "two", "bob")["status"], "needs_input")
