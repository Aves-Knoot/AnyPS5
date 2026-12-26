import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class FeatureTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="tool feature 界 ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def cli(self, script, *args):
        return subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / script), *map(str, args)],
                              capture_output=True, encoding="utf-8", timeout=15)

    def test_pulse_preview_rejects_a_directory_as_the_command_path(self):
        result = self.cli("preview_pad_input.py", self.root, "cross")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("controller command must be a regular file", result.stderr)

    @unittest.skipUnless(os.name == "posix", "requires the POSIX null device")
    def test_pulse_preview_rejects_a_device_as_the_command_path(self):
        result = self.cli("preview_pad_input.py", Path(os.devnull), "cross")
        self.assertEqual(result.returncode, 2)
        self.assertIn("controller command must be a regular file", result.stderr)

    def test_preview_matches_the_existing_command_reader_without_writes(self):
        from pad_input import previous_sequence
        path = self.root / "command"
        original = b"18446744073709550000 16384 300\n"
        path.write_bytes(original)
        result = self.cli("preview_pad_input.py", path, "l1+r1", "--hold-ms", 5000, "--left-stick", 0, 255, "--touch", 1919, 942, 127, 1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "18446744073709550001 3072 5000 0 255 128 128 touch(1919,942,127,1)\n")
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [path])
        captured = self.root / "captured"
        captured.write_text(result.stdout)
        self.assertEqual(previous_sequence(captured), 18446744073709550001)

    def test_invalid_and_exhausted_inputs_leave_the_destination_unchanged(self):
        path = self.root / "command"
        for extra in (["--hold-ms", "0"], ["--right-stick", "256", "0"], ["--touch", "0", "0", "128", "0"]):
            result = self.cli("preview_pad_input.py", path, "cross", *extra)
            self.assertEqual((result.returncode, result.stdout), (2, ""))
            self.assertFalse(path.exists())
        path.write_text("18446744073709551615 16384 300\n")
        result = self.cli("preview_pad_input.py", path, "cross")
        self.assertEqual((result.returncode, result.stdout), (2, ""))

    def test_preview_rejects_an_unavailable_command_parent_without_writes(self):
        non_directory = self.root / "file"
        non_directory.write_bytes(b"keep")
        for parent in (self.root / "missing", non_directory):
            with self.subTest(parent=parent):
                result = self.cli("preview_pad_input.py", parent / "command", "cross")
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn(f"directory does not exist: {parent}", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(list(self.root.iterdir()), [non_directory])
                self.assertEqual(non_directory.read_bytes(), b"keep")

    def test_preview_rejects_dangling_command_link_with_missing_target_parent(self):
        link = self.root / "command"
        target = self.root / "missing" / "command"
        from unittest.mock import patch
        import preview_pad_input

        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(Path, "is_symlink", lambda p: p == link), \
                patch.object(os, "readlink", return_value=str(target)), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), \
                self.assertRaises(SystemExit) as error:
            preview_pad_input.main([str(link), "cross"])
        self.assertEqual((error.exception.code, stdout.getvalue()), (2, ""))
        self.assertIn(f"directory does not exist: {target.parent}", stderr.getvalue())
        self.assertFalse(target.parent.exists())

    @unittest.skipUnless(os.name == "posix", "requires POSIX path traversal")
    def test_controller_tools_reject_unreachable_command_aliases(self):
        import pad_input
        import pad_timeline
        import preview_pad_input

        timeline = self.root / "sequence.json"
        timeline.write_text(json.dumps({"version": 1, "events": [{"at_ms": 0, "hold_ms": 100, "buttons": ["cross"]}]}))
        command = self.root / "command"
        alias = self.root / "alias"
        alias.symlink_to(command.name)
        other = self.root / "other"
        for target in ("missing/../other", "other/../other", "other/", "absent/", "alias", "other"):
            destination = f"{alias}/" if target == "other" else str(alias)
            command.symlink_to(target)
            for tool, args in ((pad_input, [destination, "cross"]), (pad_timeline, [str(timeline), destination]),
                               (preview_pad_input, [destination, "cross"])):
                with self.subTest(target=target, tool=tool.__name__):
                    (self.root / "absent").unlink(missing_ok=True)
                    other.write_bytes(b"keep")
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as error:
                        tool.main(args)
                    self.assertEqual((error.exception.code, stdout.getvalue()), (2, ""))
                    self.assertTrue(stderr.getvalue())
                    self.assertEqual(other.read_bytes(), b"keep")
                    self.assertFalse((self.root / "absent").exists())
                    self.assertEqual(os.readlink(command), target)
                    self.assertEqual(os.readlink(alias), command.name)
            command.unlink()

    @unittest.skipUnless(os.name == "posix", "requires POSIX path traversal")
    def test_controller_tools_follow_valid_command_aliases(self):
        (self.root / "existing").mkdir()
        command = self.root / "command"
        command.symlink_to("existing/../active")
        alias = self.root / "alias"
        alias.symlink_to(command.name)
        active = self.root / "active"
        result = self.cli("preview_pad_input.py", alias, "cross")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(active.exists())
        result = self.cli("pad_input.py", alias, "cross")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(active.read_bytes().endswith(b" 16384 300\n"))
        self.assertEqual(alias.read_bytes(), active.read_bytes())
        self.assertTrue(command.is_symlink())
        self.assertTrue(alias.is_symlink())

    def test_preview_accepts_the_full_touch_height_that_pad_input_queues(self):
        from pad_input import previous_sequence
        path = self.root / "command"
        for y in (943, 1079):
            with self.subTest(y=y):
                result = self.cli("preview_pad_input.py", path, "release", "--touch", 1919, y, 127, 1)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(result.stdout.endswith(f" 0 300 touch(1919,{y},127,1)\n"), result.stdout)
                self.assertFalse(path.exists())
                captured = self.root / "captured"
                captured.write_text(result.stdout)
                self.assertEqual(previous_sequence(captured), int(result.stdout.split()[0]))
        result = self.cli("preview_pad_input.py", path, "release", "--touch", 0, 1080, 0, 1)
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
