import io
import json
from contextlib import redirect_stdout, redirect_stderr
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from arcloom_cli.__main__ import main


class Limits(TestCase):
    def test_cli_denies_shipping_and_does_not_weaken_locked_profiles(self):
        with TemporaryDirectory() as directory:
            args = ["cli","Where is ORD-1001?","--trace-dir",directory,"--deny-tool","track_order"]
            buf = io.StringIO()
            with patch("sys.argv",args), redirect_stdout(buf):
                main()
            result = json.loads(buf.getvalue())
            self.assertEqual(result["tree_tool_calls"],0)
            self.assertGreater(result["missing_usage"],0)
            for options in (["--config","file.json"],["--timeout","0"]):
                with patch("sys.argv",args + options), redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        main()
