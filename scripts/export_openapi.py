#!/usr/bin/env python3
"""Write the API's OpenAPI document to docs/openapi.json.

    python scripts/export_openapi.py          # regenerate
    python scripts/export_openapi.py --check  # exit 1 if docs/openapi.json is out of date (used by CI)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

TARGET = ROOT / "docs" / "openapi.json"


def render() -> str:
    settings = Settings(_env_file=None, app_env="test", jwt_secret="x" * 40, odoo_api_key="x",
                        database_url="sqlite+aiosqlite:///:memory:")
    return json.dumps(create_app(settings).openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    current = render()
    if "--check" in sys.argv:
        if not TARGET.exists() or TARGET.read_text() != current:
            sys.exit("docs/openapi.json is out of date. Run: python scripts/export_openapi.py")
        print("docs/openapi.json is up to date")
    else:
        TARGET.write_text(current)
        print(f"Wrote {TARGET.relative_to(ROOT)}")
