"""List API routes whose success response has no schema in /openapi.json (issue #25).

Usage: PYTHONPATH=. python scripts/check_openapi_responses.py
Exit code 1 if any route is missing a response schema. 204 (no body) and redirects
are fine without one.
"""

import sys

from src.app import app


def main() -> int:
    spec = app.openapi()
    missing, total = [], 0
    for path, ops in sorted(spec["paths"].items()):
        for method, op in sorted(ops.items()):
            if method == "head":  # a HEAD response has no body by definition
                continue
            total += 1
            ok = False
            for code, resp in op.get("responses", {}).items():
                if code in ("204", "302", "307"):
                    ok = True
                if not code.startswith("2"):
                    continue
                for media in resp.get("content", {}).values():
                    schema = media.get("schema") or {}
                    # a bare {} or {"type": "object"} with no properties is an untyped dict
                    if schema.get("$ref") or schema.get("properties") or schema.get("items") \
                            or schema.get("anyOf") or schema.get("type") in ("string", "array"):
                        ok = True
            if not ok:
                missing.append(f"{method.upper():6} {path}")
    print(f"{total} operations, {len(missing)} without a typed success response")
    for line in missing:
        print("  MISSING", line)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
