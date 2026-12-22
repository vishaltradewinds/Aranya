"""Check frontend API route builders against the actual FastAPI OpenAPI surface.

This is a source-contract check only. It imports the app in an isolated test
profile while disabling the module-import schema bootstrap; it never starts the
lifespan, opens a connection, or runs database initialization.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_API = ROOT / "frontend/lib/aranya-api.ts"

# These builders intentionally point to an unmounted credential lab. Their UI
# remains capability-gated and must not be mistaken for supported API routes.
INTENTIONALLY_UNMOUNTED = {
    "/api/v1/identity/credential/challenge",
    "/api/v1/identity/credential/exchange",
}


def _builder_paths(source: str) -> dict[str, set[str]]:
    paths: dict[str, set[str]] = {}
    in_api_paths = False
    for raw in source.splitlines():
        line = raw.strip()
        if line.startswith("export const apiPaths = {"):
            in_api_paths = True
            continue
        if not in_api_paths:
            continue
        if line == "}":
            break
        match = re.match(r"([A-Za-z][A-Za-z0-9]*):\s*(.*?)[,;]?$", line)
        if not match:
            continue
        name, expression = match.groups()
        if expression in {"{", "}"} or expression.endswith(": {"):
            continue
        arrow = re.search(r"=>\s*(.*)$", expression)
        expression = arrow.group(1).strip() if arrow else expression.strip()
        if expression.endswith(","):
            expression = expression[:-1].rstrip()

        # Explicitly expand the small set of route builders whose paths contain
        # a bounded conditional or a closed string union.
        if name == "wildfireLifecycleAction":
            paths[name] = {
                "/api/v1/wildfire/units/{unit}/observations/{observation}/open-synthetic-incident",
                "/api/v1/wildfire/units/{unit}/incidents/{observation}/assign-synthetic-response",
                "/api/v1/wildfire/units/{unit}/incidents/{observation}/record-synthetic-execution",
                "/api/v1/wildfire/units/{unit}/incidents/{observation}/close-synthetic-incident",
                "/api/v1/wildfire/units/{unit}/incidents/{observation}/assess-synthetic-recovery",
            }
            continue
        if name == "taskEvidence":
            paths[name] = {
                "/api/v1/work/tasks/{id}/evidence",
                "/api/v1/work/tasks/{id}/evidence/{evidenceId}",
            }
            continue
        if name == "dossierExport":
            paths[name] = {
                "/api/v1/forest/units/{unit}/dossiers/{id}/engineering-export",
                "/api/v1/forest/units/{unit}/dossier-review/{id}/engineering-export",
            }
            continue
        if name in {"deviceKeyAction", "gatewayKeyAction"}:
            root = "devices" if name == "deviceKeyAction" else "gateway-keys"
            paths[name] = {
                f"/api/v1/forest/units/{{unit}}/asu-sets/{{set}}/{root}/{{key}}/approve-test",
                f"/api/v1/forest/units/{{unit}}/asu-sets/{{set}}/{root}/{{key}}/revoke-test",
            }
            continue

        # Evaluate the restricted concatenation grammar used by apiPaths:
        # quoted literals, segment(parameter), and direct parameter segments.
        pieces = re.split(r"\s*\+\s*", expression)
        rendered = ""
        valid = True
        for piece in pieces:
            piece = piece.strip()
            literal = re.fullmatch(r'"([^"]*)"', piece)
            segment = re.fullmatch(r"segment\(([A-Za-z_][A-Za-z0-9_]*)\)", piece)
            parameter = re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", piece)
            if literal:
                rendered += literal.group(1)
            elif segment:
                rendered += "{" + segment.group(1) + "}"
            elif parameter:
                rendered += "{" + piece + "}"
            else:
                valid = False
                break
        if valid and rendered.startswith("/api/"):
            paths[name] = {rendered}
    return paths


def _normalize_path(path: str) -> str:
    return re.sub(r"\\{[^{}]+\\}", "{}", path)


def _openapi_paths() -> set[str]:
    # Pin a harmless isolated runtime profile before importing application
    # modules. No lifespan is entered and no endpoint is invoked.
    os.environ.update({
        "ARANYA_ENV": "test",
        "ARANYA_APPLICATION_DOMAIN": "combined_lab",
        "ARANYA_SIMULATION": "true",
        "ARANYA_ALLOW_CREATE_ALL": "false",
        "DATABASE_URL": "sqlite://",
    })
    sys.path.insert(0, str(ROOT / "backend"))
    import app.db as db  # noqa: E402

    # main.py retains a legacy import-time init_db call. Replace only that
    # function reference before importing main; no schema bootstrap is allowed.
    db.init_db = lambda: None
    import app.main as main  # noqa: E402

    document = main.app.openapi()
    if document.get("info", {}).get("title") != "ARANYA API":
        raise RuntimeError("Unexpected OpenAPI application identity")
    return {_normalize_path(path) for path in document.get("paths", {})}


def main() -> int:
    source = FRONTEND_API.read_text(encoding="utf-8")
    builders = _builder_paths(source)
    if not builders:
        raise SystemExit("No frontend API path builders were discovered")

    backend_paths = _openapi_paths()
    missing: list[str] = []
    checked = 0
    for builder, patterns in sorted(builders.items()):
        for pattern in patterns:
            checked += 1
            if _normalize_path(pattern) in {_normalize_path(path) for path in INTENTIONALLY_UNMOUNTED}:
                continue
            if _normalize_path(pattern) not in backend_paths:
                missing.append(f"{builder}: {pattern}")

    if missing:
        print("Frontend API builders missing from backend OpenAPI:")
        print("\n".join(f" - {item}" for item in missing))
        return 1

    print(
        f"OpenAPI route contract passed: {len(builders)} frontend builders, "
        f"{checked} path variants, {len(backend_paths)} backend paths; "
        f"{len(INTENTIONALLY_UNMOUNTED)} credential-lab paths explicitly gated."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
