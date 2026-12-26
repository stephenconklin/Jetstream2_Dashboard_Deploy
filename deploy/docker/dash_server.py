"""Finds the project's Dash app and hands its Flask server to gunicorn.

gunicorn needs a module and the name of a server object in it. The usual
`gunicorn app:server` only works when the project has the line
`server = app.server`, a file name gunicorn can parse, and no app.run()
outside `if __name__ == "__main__":`. An app that lacks any of those still
runs with `python app.py`, so its author has no reason to know. This module
loads the main file (ENTRY_MODULE, without .py) and looks for the app itself.
"""
import importlib.util
import os
import sys

import dash
import flask

started = []


def _run(self, *_args, **_kwargs):
    """Instead of app.run(): gunicorn is already the server.

    An unguarded app.run() would otherwise start a second one while the file
    is being loaded, and never return.
    """
    started.append(self)


def _replace_run_methods():
    classes = [dash.Dash, flask.Flask]
    if importlib.util.find_spec("jupyter_dash"):
        import jupyter_dash
        classes.append(jupyter_dash.JupyterDash)
    for cls in classes:
        for name in ("run", "run_server"):
            if hasattr(cls, name):
                setattr(cls, name, _run)


def _load(stem):
    path = os.path.join(os.getcwd(), stem + ".py")
    # From the file rather than by name, so any file name works and one that
    # matches a library (code.py) isn't confused with it. Registered under its
    # name because Dash finds the assets folder through it, and because other
    # files in the project may import it.
    name = stem.replace(".", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _flask_server(value):
    if isinstance(value, dash.Dash):
        value = value.server
    return value if isinstance(value, flask.Flask) else None


def _find_server(module, file_name):
    for name in ("server", "app", "application"):
        value = getattr(module, name, None)
        found = _flask_server(value)
        if found is not None:
            return found
        # A server wrapped in middleware: callable(environ, start_response),
        # and not an ordinary function that happens to be called server.
        if name == "server" and callable(value) and not hasattr(value, "__code__") \
                and not isinstance(value, type):
            return value
    apps = []
    for value in vars(module).values():
        if isinstance(value, dash.Dash) and value not in apps:
            apps.append(value)
    if not apps:
        # Created inside a function that ran and would have started it.
        apps = [value for value in started[-1:] if _flask_server(value)]
    if len(apps) == 1:
        return _flask_server(apps[0])
    if apps:
        raise RuntimeError(
            f"{file_name} creates {len(apps)} Dash apps, so it isn't clear which "
            "to show. Add a line at the end of it that says: server = app.server "
            "(with the name of the right one).")
    raise RuntimeError(
        f"{file_name} was loaded, but it doesn't create a Dash app that can be "
        "found. Create it at the top level of the file, app = Dash(__name__), not "
        'inside a function or under if __name__ == "__main__":.')


_replace_run_methods()
_stem = os.environ.get("ENTRY_MODULE", "app")
sys.path.insert(0, os.getcwd())
server = _find_server(_load(_stem), _stem + ".py")
