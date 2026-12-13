"""Exercise the same package metadata and CLI paths that external profiles use."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from arcloom.contracts import Reply
from arcloom_cli.__main__ import main
from arcloom.discovery import load_entry_point


class DirectResponse:
    name = "direct-response"

    def step(self, session, stage):
        return Reply("ok")


direct = DirectResponse()


class ProfileDiscoveryTests(unittest.TestCase):
    def install_metadata(self, root, distribution, entries):
        info = root / f"{distribution}-1.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: {distribution}\nVersion: 1\n", encoding="utf-8",
        )
        (info / "entry_points.txt").write_text("[arcloom.profiles]\n" + entries, encoding="utf-8")

    def test_selects_only_requested_profile_and_runs_through_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.install_metadata(
                root, "example",
                "outside = arcloom_documents:DOCUMENT_PROFILE\nunused = no_such_package:bad\n",
            )
            output = io.StringIO()
            argv = ["arcloom_cli", "Can I return unopened items?", "--profile", "outside",
                    "--trace-dir", os.fspath(root / "traces")]
            with patch.object(sys, "path", [directory, *sys.path]), patch.object(sys, "argv", argv):
                with redirect_stdout(output):
                    self.assertEqual(main(), 0)
            result = json.loads(output.getvalue())
            self.assertIn("[returns#1]", result["answer"])
            self.assertEqual(result["profile"], "documents@1")

    def test_duplicate_profile_names_are_reported_before_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for distribution in ("first", "second"):
                self.install_metadata(root, distribution, "same = no_such_package:bad\n")
            with patch.object(sys, "path", [directory, *sys.path]):
                with self.assertRaisesRegex(ValueError, "Multiple installed entry points"):
                    load_entry_point("arcloom.profiles", "same")

    def test_named_strategy_overrides_the_domain_loop(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            info = root / "driver-1.dist-info"
            info.mkdir()
            (info / "METADATA").write_text("Name: driver\nVersion: 1\n", encoding="utf-8")
            (info / "entry_points.txt").write_text(
                f"[arcloom.strategies]\ndirect = {__name__}:direct\n", encoding="utf-8",
            )
            output = io.StringIO()
            argv = ["arcloom", "test", "--domain", "documents", "--strategy", "direct",
                    "--trace-dir", directory]
            with patch.object(sys, "path", [directory, *sys.path]), patch.object(sys, "argv", argv):
                with redirect_stdout(output):
                    self.assertEqual(main(), 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["answer"], "ok")
            self.assertEqual((result["strategy_steps"], result["steps"], result["tool_calls"]), (1, 0, 0))
