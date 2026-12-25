"""Write the OpenAPI spec to docs/openapi.json (or the path given as the first argument).

Usage: DATABASE_URL=sqlite:////tmp/spec.db PYTHONPATH=. python scripts/export_openapi.py [path]
tests/test_api_schemas.py fails when the committed file is out of date.
"""

import json
import sys
from pathlib import Path

from src.app import app

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "docs" / "openapi.json"


def render() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    target.write_text(render(), encoding="utf-8")
    print(f"wrote {target}")
