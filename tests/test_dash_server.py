"""dash_server.py: finding the app in a project's main file."""
import importlib.util
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

LAUNCHER = pathlib.Path(__file__).resolve().parents[1] / "deploy" / "docker"
# Prints the title of the app whose server was found.
PROBE = ("import dash_server, re; page = dash_server.server.test_client().get('/').text; "
         "print(re.search('<title>(.*?)</title>', page).group(1))")
HEAD = "from dash import Dash, html\n"


@unittest.skipUnless(importlib.util.find_spec("dash"), "the dash package isn't installed")
class Launcher(unittest.TestCase):
    def load(self, files, main):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in files.items():
                pathlib.Path(folder, name).write_text(text)
            return subprocess.run(
                [sys.executable, "-c", PROBE], cwd=folder, capture_output=True, text=True,
                timeout=60, env={**os.environ, "ENTRY_MODULE": main, "PYTHONPATH": str(LAUNCHER)})

    def serves(self, title, files, main="app"):
        result = self.load(files, main)
        self.assertEqual(result.stdout.strip(), title, result.stderr[-600:])

    def app(self, name="app", title="right"):
        return f"{name} = Dash(__name__, title='{title}')\n{name}.layout = html.Div('x')\n"

    def test_no_server_line(self):
        self.serves("right", {"app.py": HEAD + self.app()})

    def test_unguarded_run(self):
        self.serves("right", {"app.py": HEAD + self.app() + "app.run(debug=True)\n"})

    def test_any_file_and_variable_name(self):
        self.serves("right", {"my app.v2.py": HEAD + self.app("board")}, "my app.v2")

    def test_created_in_a_function(self):
        body = "".join("    " + line + "\n" for line in self.app().splitlines())
        self.serves("right", {"main.py": HEAD + f"def main():\n{body}    app.run()\nmain()\n"}, "main")

    def test_started_from_another_file(self):
        self.serves("right", {"app.py": HEAD + "app = Dash(__name__, title='right')\n",
                              "index.py": HEAD + "from app import app\napp.layout = html.Div('x')\n"},
                    "index")

    def test_server_line_settles_several(self):
        two = HEAD + self.app("a", "wrong") + self.app("b", "right")
        self.serves("right", {"app.py": two + "server = b.server\n"})
        result = self.load({"app.py": two}, "app")
        self.assertIn("creates 2 Dash apps", result.stderr)

    def test_no_app(self):
        result = self.load({"app.py": HEAD}, "app")
        self.assertIn("doesn't create a Dash app", result.stderr)


if __name__ == "__main__":
    unittest.main()
