import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from arcloom_cli.__main__ import main


@unittest.skipUnless(find_spec("arcloom_context"), "Install the context extra")
class ContextCliTests(unittest.TestCase):
    def test_context_limit_applies_to_the_built_in_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            for limit, status, calls in [(4096, "completed", 1), (300, "context_limit", 0)]:
                output = io.StringIO()
                argv = ["arcloom", "Where is ORD-1001?", "--context-limit", str(limit), "--trace-dir", folder]
                with patch.object(sys, "argv", argv), redirect_stdout(output):
                    self.assertEqual(main(), int(calls == 0))
                data = json.loads(output.getvalue())
                self.assertEqual((data["status"], data["tool_calls"]), (status, calls))
                records = Path(data["trace"]).read_text(encoding="utf-8").splitlines()
                self.assertIn("budget", json.loads(records[1])["details"])
