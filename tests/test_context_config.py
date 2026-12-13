import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from arcloom_cli.__main__ import main


@unittest.skipUnless(find_spec("arcloom_context"), "Install context extra")
class ConfigurationTests(unittest.TestCase):
    def invoke(self, config, *extra):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "config.json"
        path.write_text(json.dumps(config), encoding="utf-8-sig")
        args = ["cli", "Where is ORD-1001?", "--trace-dir", directory.name, "--context-config", str(path)]
        output = io.StringIO()
        with patch("sys.argv", args + list(extra)), redirect_stdout(output), redirect_stderr(io.StringIO()):
            self.assertEqual(main(), 0)
        return json.loads(output.getvalue())

    def test_config_reaches_trace_and_closes_named_cache(self):
        from arcloom_context import ContextPlugin, LocalCache

        cache = LocalCache()
        descriptor = ContextPlugin("cache", "test", "1", lambda: cache)
        with patch("arcloom_context.plugins.load_entry_point", return_value=descriptor):
            result = self.invoke({"limit": 4096, "reserve_output": 512, "cache": "test"})
        self.assertEqual(result["status"], "completed")
        self.assertIn("cache=test@1", Path(result["trace"]).read_text(encoding="utf8"))
        self.assertFalse(cache._values)

    def test_reject_mixed_configuration_and_invalid_selectors(self):
        config = {"limit": 4096, "reserve_output": 512}
        for data, flags in ((config, ["--context-limit", "2000"]), (config, ["--reserve-output", "200"]),
                            ([], []), (dict(config, unknown=1), []), (dict(config, cache="not-installed"), [])):
            with self.assertRaises(SystemExit) as error:
                self.invoke(data, *flags)
            self.assertEqual(error.exception.code, 2)
