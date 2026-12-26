import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CMAKE = "cmake"
SCRIPT = Path(__file__).with_name("ThreadLocalDestructors.cmake")


class ThreadLocalDestructors(unittest.TestCase):
    def test_thread_local_destructor_shards_cover_nostage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "nostage").mkdir()
            (root / "other").mkdir()
            (root / "other/ignored.exe").touch()
            nm = root / "nm"
            nm.write_text("""#!/bin/sh
shift 3
for name do
    echo "$name" >> inspected
    if [ "$name" = nostage/b.exe ]; then
        echo "$name:0010 T __mingw_cxa_thread_atexit"
    fi
done
""")
            nm.chmod(0o700)
            objdump = root / "objdump"
            objdump.write_text("""#!/bin/sh
[ "$3" = nostage/b.exe ] || exit 1
echo
echo '0010 <worker>:'
echo '    call 0020 <__cxa_thread_atexit>'
""")
            objdump.chmod(0o700)
            command = [CMAKE, f"-DMODULES={root}", f"-DNM={nm}", f"-DOBJDUMP={objdump}",
                       "-DPATTERN=*.exe", "-DSHARDS=4"]
            empty = subprocess.run([*command, "-DSHARD=0", "-P", SCRIPT], capture_output=True, text=True)
            self.assertNotEqual(empty.returncode, 0)
            self.assertIn("no modules", empty.stderr)

            (root / "a.exe").touch()
            (root / "nostage/b.exe").touch()
            results = [subprocess.run([*command, f"-DSHARD={shard}", "-P", SCRIPT], capture_output=True, text=True)
                       for shard in range(4)]
            self.assertCountEqual((root / "inspected").read_text().splitlines(), ["a.exe", "nostage/b.exe"])
            self.assertEqual([result.returncode for result in results], [0, 1, 0, 0])
            self.assertIn("nostage/b.exe: worker registers a thread_local destructor", results[1].stderr)

    def test_thread_local_destructor_nm_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "first.prx").touch()
            (root / "second.prx").touch()
            nm = root / "nm"
            nm.write_text("""#!/bin/sh
echo 'first.prx:0010 T worker'
echo 'failed to read symbols' >&2
exit 1
""")
            nm.chmod(0o700)
            result = subprocess.run([CMAKE, f"-DMODULES={root}", f"-DNM={nm}", "-P", SCRIPT],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("failed to read symbols", " ".join(result.stderr.split()))
            self.assertIn("second.prx", result.stderr)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        CMAKE = sys.argv.pop(1)
    unittest.main()
