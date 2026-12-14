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

    def test_inherited_recipe_and_changed_file(self):
        from arcloom_config import assemble, read_recipe

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "base.json").write_text(json.dumps(dict(schema=1, revision="v1", profile="shipping")))
            path = root / "case.json"
            path.write_text(json.dumps(dict(extends="base.json", revision="v2", inputs={"data": "data.txt"})))
            data = root / "data.txt"
            data.write_text("one")
            lock = root / "lock.json"
            args = ["cli", "Where is ORD-1001?", "--config", str(path), "--lock", str(lock),
                    "--trace-dir", folder]
            with patch("arcloom_config.load_entry_point", return_value=SHIPPING_PROFILE) as factory:
                with assemble(read_recipe(path)) as app:
                    lock.write_text(json.dumps(app.lock))
                output = io.StringIO()
                with patch("sys.argv", args), redirect_stdout(output):
                    self.assertEqual(main(), 0)
                self.assertIn("/v2/", json.loads(output.getvalue())["profile"])
                data.write_text("two")
                factory.reset_mock()
                with patch("sys.argv", args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    main()
                factory.assert_not_called()
