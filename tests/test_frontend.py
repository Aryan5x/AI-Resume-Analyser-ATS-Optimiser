"""
Frontend integration checks (no browser needed):
  * every page is served by the backend and its module script exists
  * every JS file passes `node --check` (syntax) when Node.js is available
  * every API path the frontend calls exists in the FastAPI app (method + path template)
  * relative module imports resolve to real files
"""
from __future__ import annotations

import re
import shutil
import subprocess

import pytest
from conftest import ROOT

FRONT = ROOT / "frontend"
PAGES = sorted(p.name for p in FRONT.glob("*.html"))
JS = sorted(FRONT.rglob("*.js"))


@pytest.mark.parametrize("page", PAGES)
def test_pages_served_and_scripts_exist(client, page):
    r = client.get(f"/{page}")
    assert r.status_code == 200 and "<!doctype html>" in r.text.lower()
    for src in re.findall(r'<script type="module" src="([^"]+)"', r.text):
        assert (FRONT / src.lstrip("/")).exists(), src
        assert client.get(src).status_code == 200


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
@pytest.mark.parametrize("js", JS, ids=lambda p: p.name)
def test_js_syntax(js):
    res = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_module_imports_resolve():
    for js in JS:
        for imp in re.findall(r'from "(\.[^"]+)"', js.read_text(encoding="utf-8")):
            assert (js.parent / imp).resolve().exists(), f"{js.name} imports missing {imp}"


def _routes(app):
    """(methods, path-regex, concrete-path) for every API route, from the OpenAPI schema (stable across FastAPI versions)."""
    out = []
    for path, ops in app.openapi()["paths"].items():
        if path.startswith("/api"):
            pattern = "^" + re.sub(r"\{[^}]+\}", "[^/]+", path) + "$"
            out.append(({m.upper() for m in ops}, re.compile(pattern), re.sub(r"\{[^}]+\}", "1", path)))
    return out


def test_frontend_api_calls_exist():
    from app.main import app
    routes = _routes(app)
    call = re.compile(r'api\.(get|post|put|patch|del|upload|download)\(\s*[`"](/api/[^`"?]*)')
    missing = []
    for js in JS:
        for method, path in call.findall(js.read_text(encoding="utf-8")):
            http = {"get": "GET", "download": "GET", "post": "POST", "upload": "POST", "put": "PUT", "patch": "PATCH", "del": "DELETE"}[method]
            concrete = re.sub(r"\$\{[^}]+\}", "1", path)
            # a ${...} segment may be an id OR a route name chosen at runtime (e.g. /api/auth/${mode})
            js_rx = re.compile("^" + "[^/]+".join(re.escape(p) for p in re.split(r"\$\{[^}]+\}", path)) + "$")
            if not any(http in m and (rx.match(concrete) or js_rx.match(c)) for m, rx, c in routes):
                missing.append(f"{js.name}: {http} {path}")
    assert not missing, missing
