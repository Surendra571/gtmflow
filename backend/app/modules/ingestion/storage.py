"""Local staging storage adapter for uploaded CSV import files."""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings


class ImportStorageAdapter:
    """Stores and retrieves uploaded CSV files in the configured local staging directory."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def put_bytes(self, object_key: str, content: bytes) -> bool:
        """Store bytes in local staging. Returns False (external object storage disabled)."""
        local_path = Path(self.settings.import_staging_dir) / object_key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(content)
        return False

    def get_bytes(self, object_key: str) -> bytes:
        """Read bytes from local staging."""
        local_path = Path(self.settings.import_staging_dir) / object_key
        return local_path.read_bytes()
