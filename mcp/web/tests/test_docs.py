"""web_docs: picks a library and returns its docs. Run: mcp/web/.venv/bin/python -m unittest discover mcp/web/tests"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import web_tools as w  # noqa: E402

LIBS = {"results": [
    {"id": "/fork/wgpu-demo", "title": "wgpu demo", "trustScore": 3, "totalSnippets": 4},
    {"id": "/gfx-rs/wgpu", "title": "Wgpu", "trustScore": 9.5, "totalSnippets": 900},
]}


class Docs(unittest.TestCase):
    def call(self, *args, libs=LIBS, text="### Create surface\ncode", **kw):
        seen = []

        def get(path, params):
            seen.append((path, params))
            return libs if path == "libs/search" else text
        with mock.patch.object(w, "_context7", get):
            return w.docs(*args, **kw), seen

    def test_prefers_exact_title_and_names_the_source(self):
        out, seen = self.call("wgpu", "create a surface")
        self.assertEqual(seen[1][1]["libraryId"], "/gfx-rs/wgpu")
        self.assertIn("/gfx-rs/wgpu", out)
        self.assertIn("Create surface", out)
        self.assertIn("/fork/wgpu-demo", out)  # the alternative, in case the pick was wrong

    def test_library_id_skips_the_search(self):
        _, seen = self.call("/gfx-rs/wgpu", "x")
        self.assertEqual([p for p, _ in seen], ["context"])

    def test_long_docs_are_cut(self):
        out, _ = self.call("wgpu", "x", text="a" * 50_000)
        self.assertLess(len(out), w.DOCS_CHARS + 500)

    def test_unknown_library_points_to_search(self):
        with self.assertRaisesRegex(w.ToolError, "web_search"):
            self.call("nope", "x", libs={"results": []})

    def test_service_errors_point_to_search(self):
        def status(code):
            return lambda *a, **k: w.httpx.Response(code, text="x")

        def offline(*a, **k):
            raise w.httpx.ConnectError("no route")
        for get in (status(429), status(500), offline):
            with mock.patch.object(w.httpx, "get", get), self.assertRaisesRegex(w.ToolError, "web_search"):
                w.docs("wgpu", "x")


if __name__ == "__main__":
    unittest.main()
