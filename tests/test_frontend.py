"""
Frontend integration checks for the React app (no browser needed):
  * the backend serves the built single-page app for client routes, keeps /api 404s as JSON, serves hashed assets
  * old .html addresses still reach the app (it redirects them client-side)
  * every API path the frontend calls exists in the FastAPI app (method + path template)
  * relative imports in frontend/src resolve to real files
  * the production build succeeds (when Node.js and node_modules are available)
"""
from __future__ import annotations

import re
import shutil
import subprocess

import pytest
from conftest import ROOT

FRONT = ROOT / "frontend"
SRC = FRONT / "src"
DIST = FRONT / "dist"
SOURCES = sorted([*SRC.rglob("*.js"), *SRC.rglob("*.jsx")])
needs_dist = pytest.mark.skipif(not (DIST / "index.html").exists(), reason="frontend not built (npm run build)")


@needs_dist
@pytest.mark.parametrize("path", ["/", "/auth", "/dashboard", "/analysis/12", "/resumes/3", "/pricing", "/auth.html", "/dashboard.html", "/no/such/page"])
def test_spa_routes_serve_the_app(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert '<div id="root">' in r.text and "<!doctype html>" in r.text.lower()


@needs_dist
def test_api_paths_are_not_swallowed_by_the_spa(client):
    r = client.get("/api/definitely-not-a-route")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")


@needs_dist
def test_built_assets_are_served(client):
    html = client.get("/").text
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
    assert assets, "index.html references no built assets"
    for a in assets:
        assert client.get(a).status_code == 200, a


def test_sources_exist():
    assert (FRONT / "index.html").exists() and (SRC / "main.jsx").exists() and len(SOURCES) > 20


def _resolve(base, imp):
    target = (base / imp).resolve()
    return any(p.exists() for p in (target, target.with_suffix(".js"), target.with_suffix(".jsx"), target / "index.jsx", target / "index.js"))


def test_relative_imports_resolve():
    missing = []
    for f in SOURCES:
        for imp in re.findall(r'from "(\.[^"]+)"', f.read_text(encoding="utf-8")):
            if not _resolve(f.parent, imp):
                missing.append(f"{f.relative_to(SRC)} imports {imp}")
    assert not missing, missing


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
    fetched = re.compile(r'fetch\(\s*[`"](/api/[^`"?]*)')
    missing, seen = [], 0
    for f in SOURCES:
        text = f.read_text(encoding="utf-8")
        calls = call.findall(text) + [("get", p) for p in fetched.findall(text)]
        for method, path in calls:
            seen += 1
            http = {"get": "GET", "download": "GET", "post": "POST", "upload": "POST", "put": "PUT", "patch": "PATCH", "del": "DELETE"}[method]
            concrete = re.sub(r"\$\{[^}]+\}", "1", path)
            # a ${...} segment may be an id OR a route name chosen at runtime (e.g. /api/pro/${ENDPOINT[tab]})
            js_rx = re.compile("^" + "[^/]+".join(re.escape(p) for p in re.split(r"\$\{[^}]+\}", path)) + "$")
            if not any(http in m and (rx.match(concrete) or js_rx.match(c)) for m, rx, c in routes):
                missing.append(f"{f.relative_to(SRC)}: {http} {path}")
    assert seen > 50, "the scanner found suspiciously few API calls"
    assert not missing, missing


@pytest.mark.skipif(shutil.which("npm") is None or not (FRONT / "node_modules").exists(), reason="Node.js / node_modules not available")
def test_production_build(tmp_path):
    npx = shutil.which("npx")
    res = subprocess.run([npx, "vite", "build", "--outDir", str(tmp_path / "dist"), "--emptyOutDir", "--logLevel", "error"],
                         cwd=FRONT, capture_output=True, text=True, timeout=300)
    assert res.returncode == 0, res.stdout + res.stderr
    assert (tmp_path / "dist" / "index.html").exists()
