"""Repo-level guards: the committed OpenAPI document matches the code, and the secret generator meets the app's rules."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings

ROOT = Path(__file__).resolve().parents[3]


def test_committed_openapi_is_current():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "export_openapi.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr or r.stdout


def test_generated_secrets_satisfy_production_validation():
    spec = importlib.util.spec_from_file_location("gen_secrets", ROOT / "scripts" / "gen_secrets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    s = mod.generate()
    assert len(set(s.values())) == 3
    Settings(_env_file=None, app_env="production", serverless=True, jwt_secret=s["JWT_SECRET"], odoo_api_key="k",
             database_url="postgresql://u:p@h-pooler/db", odoo_url="https://x.ts.net",
             tunnel_secret=s["TUNNEL_SECRET"], cron_secret=s["CRON_SECRET"])


def test_caddyfile_exposes_only_the_two_paths_the_api_needs():
    text = (ROOT / "deploy" / "caddy" / "Caddyfile").read_text()
    assert "bind 127.0.0.1" in text and "path /json/2/* /my/invoices/*" in text
    assert 'respond "Forbidden" 403' in text


def test_vercel_entrypoint_serves_fastapi_routes_without_rewriting_paths():
    config = json.loads((ROOT / "apps" / "api" / "vercel.json").read_text())
    assert "rewrites" not in config

    spec = importlib.util.spec_from_file_location("vercel_entrypoint", ROOT / "apps" / "api" / "index.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    response = TestClient(module.app).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
