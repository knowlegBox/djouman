"""Horodatages UTC compatibles avec le stockage SQLite historique sans fuseau."""
from datetime import datetime, timezone


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)
