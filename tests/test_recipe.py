import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from arcloom_cli.__main__ import main
from arcloom_shipping import SHIPPING_PROFILE


@unittest.skipUnless(find_spec("arcloom_config"), "Install the config extra")
class RecipeTests(unittest.TestCase):
    def test_config_and_trace(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ship.json"
            path.write_text(json.dumps(dict(schema=1, revision="v1", profile="shipping")), encoding="utf8")
            args = ["cli", "Where is ORD-1001?", "--config", str(path), "--trace-dir", directory]
            buf = io.StringIO()
            with patch("arcloom_config.load_entry_point", return_value=SHIPPING_PROFILE):
                with patch("sys.argv", args), redirect_stdout(buf):
                    self.assertEqual(main(), 0)
            result = json.loads(buf.getvalue())
            self.assertEqual((result["tree_steps"], result["tree_tool_calls"]), (2, 1))
            self.assertIn("/v1/", result["profile"])
            with patch("sys.argv", args + ["--retry"]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    main()
