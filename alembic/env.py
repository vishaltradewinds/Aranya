"""Retired root migration environment; historical revision retained for audit.

The root alembic.ini now delegates to backend/alembic. Never apply or stamp
the legacy root revision automatically. A database stamped 0001_initial
requires an independently reviewed catalog and data reconciliation.
"""
raise RuntimeError(
    "Legacy root Alembic environment is retired; use the canonical backend migration chain"
)
