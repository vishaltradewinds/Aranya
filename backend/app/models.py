"""Compatibility exports; canonical ORM mappings are defined in app.db.

Retain old import paths without constructing duplicate SQLAlchemy tables.
"""
from .db import Base, OrganizationRecord, UserRecord, LotTransitionRecord

__all__ = ["Base", "OrganizationRecord", "UserRecord", "LotTransitionRecord"]
