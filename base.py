"""
app/db/base.py
--------------
Declarative base for all SQLAlchemy ORM models.
Import all models here so Alembic can auto-detect them.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base for all models."""
    pass


# ── Import models so Alembic sees them ───────────────────────
# (keep this section at the bottom of the file)
from app.models.complaint import Complaint          # noqa: E402, F401
from app.models.fir import FIR                      # noqa: E402, F401
from app.models.conversation import Conversation    # noqa: E402, F401
