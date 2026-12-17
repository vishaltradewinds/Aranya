#!/usr/bin/env python3
"""Remove ephemeral credentials from CI evidence before artifact retention.

The raw test evidence is useful, but runner masking directives and values printed
by fixture probes must never be copied verbatim into downloadable artifacts.
This script edits only the disposable evidence directory passed by the workflow.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) == 2 else None
if ROOT is None or not ROOT.is_dir():
    raise SystemExit("usage: sanitize_artifact_evidence.py EVIDENCE_DIRECTORY")

patterns = {
    "postgres_url": re.compile(
        r"(?i)(postgres(?:ql)?(?:\+[-a-z0-9_]+)?://)[^@\s\"']+@"
    ),
    "jwt": re.compile(
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
    ),
    "bearer": re.compile(
        r"(?i)(\bBearer\s+)[A-Za-z0-9._~+/-]+=*"
    ),
    "credential_assignment": re.compile(
        r"(?im)(\b(?:DATABASE_URL|(?:ARANYA_)?(?:JWT_)?(?:SECRET|PASSWORD|TOKEN)|"
        r"CLIENT_SECRET|ACCESS_TOKEN|REFRESH_TOKEN)\s*[=:]\s*)[^\s,;]+"
    ),
    "credential_field": re.compile(
        r"(?i)([\"'](?:password|client_secret|access_token|refresh_token|"
        r"authorization|cookie)[\"']\s*:\s*[\"'])[^\"']*([\"'])"
    ),
}

counts: dict[str, int] = {key: 0 for key in patterns}
files_changed: list[str] = []
for path in sorted(ROOT.rglob("*")):
    if not path.is_file() or path.is_symlink():
        continue
    try:
        original = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue

    # GitHub workflow command values are themselves secrets; remove those lines.
    lines = original.splitlines(keepends=True)
    kept = []
    for line in lines:
        if "::add-mask::" in line:
            counts["add_mask_line"] = counts.get("add_mask_line", 0) + 1
            continue
        kept.append(line)
    sanitized = "".join(kept)

    for name, pattern in patterns.items():
        sanitized, count = pattern.subn(
            lambda match: (
                (match.group(1) + "[REDACTED]" + match.group(2))
                if name == "credential_field"
                else (match.group(1) + "[REDACTED]" if name in ("postgres_url", "bearer", "credential_assignment") else "[REDACTED]")
            ),
            sanitized,
        )
        counts[name] += count

    if sanitized != original:
        path.write_text(sanitized, encoding="utf-8")
        files_changed.append(path.relative_to(ROOT).as_posix())

# Fail closed: no mask command, credential-bearing DB URL, JWT, or bearer token
# may remain in text evidence that is about to be checksummed and uploaded.
for path in ROOT.rglob("*"):
    if not path.is_file() or path.is_symlink():
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    if "::add-mask::" in text:
        raise SystemExit(f"Unredacted workflow mask directive remains in {path}")
    if patterns["postgres_url"].search(text) or patterns["jwt"].search(text) or patterns["bearer"].search(text):
        raise SystemExit(f"Unredacted credential pattern remains in {path}")

summary = {
    "contract": "ARANYA-CI-EVIDENCE-REDACTION/1",
    "files_changed": files_changed,
    "redactions": counts,
    "secrets_or_tokens_emitted": False,
}
(ROOT / "artifact-redaction-summary.json").write_text(
    json.dumps(summary, sort_keys=True, indent=2) + "\n", encoding="utf-8"
)
print("ARTIFACT_EVIDENCE_REDACTION " + json.dumps(summary, sort_keys=True))
