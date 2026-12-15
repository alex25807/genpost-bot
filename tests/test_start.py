import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class StartEntrypointTests(unittest.TestCase):
    def test_start_py_parses_and_runs_both_processes(self):
        source = (ROOT / "start.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        self.assertTrue(any(isinstance(node, ast.FunctionDef) and node.name == "main" for node in tree.body))
        self.assertIn("main.py", source)
        self.assertIn("app.genpost_bot", source)

    def test_procfile_and_railway_start_command(self):
        procfile = (ROOT / "Procfile").read_text(encoding="utf-8")
        self.assertIn("python start.py", procfile)
        railway = (ROOT / "railway.toml").read_text(encoding="utf-8")
        self.assertIn("python start.py", railway)
        nixpacks = (ROOT / "nixpacks.toml").read_text(encoding="utf-8")
        self.assertIn("python start.py", nixpacks)

    def test_root_bot_is_thin_wrapper(self):
        source = (ROOT / "genpost_bot.py").read_text(encoding="utf-8")
        self.assertIn("from app.genpost_bot import GenPostDialogBot", source)
        self.assertLess(len(source.splitlines()), 40)


if __name__ == "__main__":
    unittest.main()
