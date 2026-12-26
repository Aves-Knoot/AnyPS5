import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import progress


def scan(source):
    with tempfile.TemporaryDirectory() as directory:
        library = Path(directory) / "libSceExample"
        library.mkdir()
        (library / "Export.cpp").write_text(source)
        return progress.scan_library(library)


STUB_BODY = "{ NotImplemented_nid_no_patch(__func__); return 0; }\n"
CALLER = "int APS5_VABI sceExampleCall() { return Helper(); }\n"


class WrapperTests(unittest.TestCase):
    def assertTodo(self, source):
        group = scan(source)
        self.assertEqual(group["done_names"], [])
        self.assertEqual(group["todo_names"], ["sceExampleCall"])

    def test_non_static_helper_in_anonymous_namespace(self):
        self.assertTodo("namespace {\nint Helper() " + STUB_BODY + "}\n" + CALLER)

    def test_noexcept_helper(self):
        self.assertTodo("static int Helper() noexcept " + STUB_BODY + CALLER)

    def test_trailing_return_type_helper(self):
        self.assertTodo("static auto Helper() -> int " + STUB_BODY + CALLER)

    def test_pointer_next_to_name_helper(self):
        self.assertTodo("static int *Helper() { NotImplemented_nid_no_patch(__func__); return nullptr; }\n" + CALLER)

    def test_static_helper_still_works(self):
        self.assertTodo("static int Helper() " + STUB_BODY + CALLER)

    def test_multi_line_return_type_helper_is_pending(self):
        self.assertTodo("static const std::string\n&Helper() " + STUB_BODY + CALLER)

    def test_comment_only_lines_leave_no_blank_line_runs(self):
        text = "int x;\n// first\n\n" + "/* second */\n" * 3 + "int y;\n"
        self.assertEqual(re.findall(r"\n[ \t]*\n", progress.code(text)), [])

    def test_explicit_template_helper_keeps_caller_pending(self):
        group = scan(
            "template<typename T>\nstatic int Helper(int v) " + STUB_BODY +
            "static int Helper(int v, int w) " + STUB_BODY +
            "template<typename T, bool Flag = false>\nstatic int Inferred(T v) " + STUB_BODY +
            "template<typename T>\nstatic int Helper(int v, int w) { return v + w; }\n"
            "static int Forward(int v) { return Helper<Box<Pair<int, int>>> (v); }\n"
            "int APS5_VABI Deduced(int v) { return Inferred(v); }\n"
            "int APS5_VABI Named(int v) { return Inferred<int>(v); }\n"
            "int APS5_VABI Explicit(int v) { return Helper<std::int8_t>(v); }\n"
            "int APS5_VABI Global(int v) { int Helper = 0; return ::Helper<int>(Helper); }\n"
            "int APS5_VABI Nested(int v) { return Forward(v); }\n"
            "int APS5_VABI Overload(int v) { return Helper<int>(v, v); }\n"
            "int APS5_VABI Less(int v) { int Helper = 0; return Helper < v > (0); }\n"
            "int APS5_VABI Comma(int v) { int x = 1, Helper = 2; return Helper < v > (0); }\n"
            "int APS5_VABI Scope(int v) { { int Helper = 1; } return Helper<int>(v); }\n"
            "int APS5_VABI Dependent(Object& obj, int v) { return obj.template Helper<int>(v); }\n"
            "int APS5_VABI Local(Object& obj, int v) { return obj.Helper<int>(v); }\n"
        )
        self.assertEqual(sorted(group["todo_names"]), ["Deduced", "Explicit", "Global", "Named", "Nested", "Scope"])
        self.assertEqual(sorted(group["done_names"]), ["Comma", "Dependent", "Less", "Local", "Overload"])

    def test_nested_helpers_are_pending_in_either_source_order(self):
        for helpers in (
            "int Last() { NotImplemented_nid_no_patch(__func__); return 0; }\n"
            "int Middle() { return Last(); }\nint Helper() { return Middle(); }\n",
            "int Helper() { return Middle(); }\nint Middle() { return Last(); }\n"
            "int Last() { NotImplemented_nid_no_patch(__func__); return 0; }\n",
        ):
            with self.subTest(helpers=helpers):
                self.assertTodo(helpers + CALLER)

    def test_recursive_helper_chain_reaching_stub_is_pending(self):
        self.assertTodo("int Helper() { return Middle(); }\n"
                        "int Middle() { if (false) return Helper(); "
                        "NotImplemented_nid_no_patch(__func__); return 0; }\n" + CALLER)

    def test_recursive_helpers_without_stub_stay_done(self):
        group = scan("int Helper() { return Middle(); }\n"
                     "int Middle() { return Helper(); }\n" + CALLER)
        self.assertEqual(group["done_names"], ["sceExampleCall"])
        self.assertEqual(group["todo_names"], [])

    def test_helper_chain_uses_whole_call_identifiers(self):
        group = scan("int Last() { NotImplemented_nid_no_patch(__func__); return 0; }\n"
                     "int Helper() { return NotLast(); }\n" + CALLER)
        self.assertEqual(group["done_names"], ["sceExampleCall"])
        self.assertEqual(group["todo_names"], [])

    def test_overloaded_helper_keeps_each_stub_path(self):
        self.assertTodo("int Helper() { NotImplemented_nid_no_patch(__func__); return 0; }\n"
                        "int Helper(int value) { return value; }\n" + CALLER)

    def test_unrelated_helper_stays_done(self):
        group = scan("namespace {\nint Other() { return 1; }\nint Helper() " + STUB_BODY + "}\n"
                     "int APS5_VABI sceExampleCall() { return Other(); }\n")
        self.assertEqual(group["done_names"], ["sceExampleCall"])
        self.assertEqual(group["todo_names"], [])


if __name__ == "__main__":
    unittest.main()
