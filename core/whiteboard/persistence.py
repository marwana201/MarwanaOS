"""MarwanaOS Whiteboard 1.0 — Document Persistence Engine.

Handles safe atomic storage, backup generation, schema validation, backward-compatible
migration from legacy versions (v1, v2, v3 to modern v4), and non-blocking autosave
with crash recovery detection.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import json
import os
from pathlib import Path
import shutil
import time
from typing import Any

from core.data_store import data_dir
from core.whiteboard.document import (
    CURRENT_FORMAT_VERSION,
    DOCUMENT_FORMAT,
    PageBackground,
    WhiteboardDocument,
    WhiteboardPage,
)


class DocumentStatus(str, Enum):
    """Lifecycle status states for an active Whiteboard document."""

    NEW = "new"              # Unsaved new document
    MODIFIED = "modified"    # Unsaved in-memory changes
    SAVED = "saved"          # In sync with disk
    AUTOSAVED = "autosaved"  # Unsaved changes written to local autosave cache
    RECOVERED = "recovered"  # Restored from autosave after abrupt exit


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class WhiteboardPersistence:
    """Manages document persistence, atomic saves, backups, and autosave recovery."""

    AUTOSAVE_DIR_NAME = "whiteboard_autosaves"
    DEFAULT_WHITEBOARDS_DIR = "whiteboards"

    @classmethod
    def get_autosave_dir(cls) -> Path:
        """Return the directory dedicated to autosave snapshots."""
        return data_dir(cls.AUTOSAVE_DIR_NAME)

    @classmethod
    def get_whiteboards_dir(cls) -> Path:
        """Return the default directory for saved whiteboards."""
        return data_dir(cls.DEFAULT_WHITEBOARDS_DIR)

    # -------------------------------------------------------------------------
    # Validation & Migration
    # -------------------------------------------------------------------------

    @classmethod
    def validate_document_dict(cls, data: Any) -> tuple[bool, str, int]:
        """Validate whether a dictionary conforms to any recognized Whiteboard schema.

        Returns (is_valid, error_reason, detected_version).
        """
        if not isinstance(data, dict):
            return False, "Data is not a JSON object", 0

        # Modern format (v4)
        if data.get("format") == DOCUMENT_FORMAT:
            version = int(data.get("version", CURRENT_FORMAT_VERSION))
            if "pages" not in data or not isinstance(data["pages"], list):
                return False, "Modern document missing 'pages' list", version
            return True, "Valid modern document", version

        # Legacy version 3 or 2
        if "version" in data and isinstance(data["version"], int):
            ver = data["version"]
            if "pages" in data and isinstance(data["pages"], list):
                return True, f"Valid legacy v{ver} document", ver
            elif "objects" in data and isinstance(data["objects"], list):
                return True, f"Valid legacy v{ver} flat document", ver

        # Legacy version 1 (unversioned, just objects)
        if "objects" in data and isinstance(data["objects"], list):
            return True, "Valid legacy v1 flat document", 1

        return False, "Unrecognized whiteboard document schema", 0

    @classmethod
    def migrate_document_dict(cls, data: dict[str, Any]) -> tuple[dict[str, Any], bool, str]:
        """Upgrade legacy v1, v2, v3 dictionaries to modern v4 format in-memory.

        Does NOT overwrite any files on disk without explicit user command.
        """
        is_valid, reason, ver = cls.validate_document_dict(data)
        if not is_valid:
            return data, False, f"Cannot migrate invalid document: {reason}"

        if ver >= CURRENT_FORMAT_VERSION and data.get("format") == DOCUMENT_FORMAT:
            return data, False, "Document is already modern version 4"

        # Construct modernized dict
        doc_id = str(data.get("id") or f"doc_{int(time.time())}")
        title = str(
            data.get("metadata", {}).get("title")
            or data.get("title")
            or "Gemigreerd Whiteboard"
        )
        created_at = str(
            data.get("metadata", {}).get("created_at")
            or data.get("created_at")
            or _now_iso()
        )

        modern_pages: list[dict[str, Any]] = []

        if "pages" in data and isinstance(data["pages"], list):
            for i, p_data in enumerate(data["pages"]):
                if not isinstance(p_data, dict):
                    continue
                # Preserve all existing keys (incl. v5 'viewport') and normalize known ones
                modern_page = dict(p_data)
                modern_page["id"] = str(p_data.get("id") or f"pg_{i + 1}")
                modern_page["name"] = str(p_data.get("name") or f"Pagina {i + 1}")

                # Modernize background
                bg_dict = p_data.get("background")
                if not isinstance(bg_dict, dict):
                    has_grid = bool(p_data.get("grid", False))
                    g_size = float(p_data.get("grid_size", 25.0))
                    bg_dict = {
                        "type": "grid" if has_grid else "blank",
                        "size": g_size,
                        "color": "#162334",
                        "fill_color": "#09111D",
                        "subdivisions": 5,
                    }
                modern_page["background"] = bg_dict
                modern_page["objects"] = list(p_data.get("objects", []))
                modern_page.setdefault("viewport", {})

                modern_pages.append(modern_page)
        elif "objects" in data and isinstance(data["objects"], list):
            # Flat v1 document
            modern_pages.append({
                "id": "pg_1",
                "name": "Pagina 1",
                "background": {
                    "type": "grid",
                    "size": 25.0,
                    "color": "#162334",
                    "fill_color": "#09111D",
                    "subdivisions": 5,
                },
                "objects": list(data.get("objects", [])),
                "viewport": {},
            })

        modernized = {
            "format": DOCUMENT_FORMAT,
            "version": CURRENT_FORMAT_VERSION,
            "id": doc_id,
            "metadata": {
                "title": title,
                "author": "Marwana20",
                "created_at": created_at,
                "updated_at": _now_iso(),
                "migrated_from_version": ver,
            },
            "active_page_index": int(data.get("active_page_index", data.get("page", 0))),
            "pages": modern_pages,
        }

        return modernized, True, f"Succesvol gemigreerd van v{ver} naar v{CURRENT_FORMAT_VERSION}"

    # -------------------------------------------------------------------------
    # Atomic Saving & Backups
    # -------------------------------------------------------------------------

    @classmethod
    def create_backup(cls, path: Path | str) -> Path | None:
        """Create a `.bak` backup copy of an existing file before rewriting."""
        target = Path(path)
        if not target.exists() or not target.is_file():
            return None

        backup_path = target.with_suffix(target.suffix + ".bak")
        try:
            shutil.copy2(target, backup_path)
            return backup_path
        except OSError:
            return None

    @classmethod
    def save_document(
        cls,
        document: WhiteboardDocument,
        path: Path | str,
        create_backup: bool = True,
    ) -> tuple[bool, str]:
        """Save a WhiteboardDocument to disk using safe atomic replacement.

        Steps:
        1. Serialize to JSON.
        2. Write to a temporary file in the same directory (.tmp).
        3. Flush and sync to disk.
        4. Optional backup creation (.bak).
        5. Atomically replace the destination file.
        """
        dest_path = Path(path).resolve()
        dest_path.parent.mkdir(parents=True, exist_ok=True)

        # 1. Update timestamp and serialize
        document.updated_at = _now_iso()
        doc_dict = document.to_dict()

        try:
            payload = json.dumps(doc_dict, ensure_ascii=False, indent=2)
        except Exception as e:
            return False, f"Serialisatiefout: {e}"

        # 2. Write to temporary file on the same filesystem
        tmp_path = dest_path.with_name(f".{dest_path.name}.{os.getpid()}.tmp")
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())

            # Verify written content before replacing
            if tmp_path.stat().st_size == 0:
                tmp_path.unlink(missing_ok=True)
                return False, "Tijdelijk bestand is leeg; opslaan afgebroken"

            # 3. Create backup if requested and destination exists
            if create_backup and dest_path.exists():
                cls.create_backup(dest_path)

            # 4. Atomic rename / replace
            os.replace(tmp_path, dest_path)
            return True, f"Succesvol opgeslagen naar {dest_path.name}"

        except Exception as e:
            # Clean up temporary file on failure
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            return False, f"Fout bij opslaan: {e}"

    # -------------------------------------------------------------------------
    # Loading & Metadata Probe
    # -------------------------------------------------------------------------

    @classmethod
    def load_document(cls, path: Path | str) -> tuple[WhiteboardDocument | None, str]:
        """Load, validate and deserialize a WhiteboardDocument from disk."""
        target = Path(path).resolve()
        if not target.exists():
            return None, f"Bestand niet gevonden: {target}"

        try:
            raw_text = target.read_text(encoding="utf-8")
            data = json.loads(raw_text)
        except json.JSONDecodeError as jde:
            return None, f"Corrupt JSON-formaat in {target.name}: {jde}"
        except OSError as oe:
            return None, f"Bestandsfout bij openen: {oe}"

        # Validate schema
        is_valid, reason, ver = cls.validate_document_dict(data)
        if not is_valid:
            return None, f"Ongeldig whiteboard-bestand: {reason}"

        # Migrate if older version
        if ver < CURRENT_FORMAT_VERSION or data.get("format") != DOCUMENT_FORMAT:
            data, _, _ = cls.migrate_document_dict(data)

        try:
            doc = WhiteboardDocument.from_dict(data)
            return doc, "OK"
        except Exception as e:
            return None, f"Fout bij deserialiseren van objecten: {e}"

    @classmethod
    def get_document_metadata(cls, path: Path | str) -> dict[str, Any] | None:
        """Fast metadata inspection without full object parsing."""
        target = Path(path).resolve()
        if not target.exists():
            return None

        try:
            with open(target, "r", encoding="utf-8") as f:
                # Read initial segment
                header_data = json.load(f)

            is_valid, _, ver = cls.validate_document_dict(header_data)
            if not is_valid:
                return None

            meta = header_data.get("metadata", {})
            title = meta.get("title") or header_data.get("title") or target.stem
            author = meta.get("author") or header_data.get("author") or "Onbekend"
            pages = header_data.get("pages", [])
            page_count = len(pages) if isinstance(pages, list) else 1
            updated_at = meta.get("updated_at") or header_data.get("updated_at") or ""

            return {
                "path": str(target),
                "filename": target.name,
                "title": title,
                "author": author,
                "version": ver,
                "page_count": page_count,
                "updated_at": updated_at,
                "file_size_bytes": target.stat().st_size,
            }
        except Exception:
            return None

    # -------------------------------------------------------------------------
    # Autosave & Crash Recovery
    # -------------------------------------------------------------------------

    @classmethod
    def _compute_autosave_path(cls, doc_id: str, source_path: Path | str | None) -> Path:
        """Generate deterministic autosave file path for a document or draft session."""
        autosave_dir = cls.get_autosave_dir()
        if source_path:
            clean_stem = Path(source_path).stem
            return autosave_dir / f"{clean_stem}_{doc_id[:8]}.autosave.mwb"
        return autosave_dir / f"draft_{doc_id[:12]}.autosave.mwb"

    @classmethod
    def save_autosave(
        cls,
        document: WhiteboardDocument,
        source_path: Path | str | None = None,
    ) -> Path | None:
        """Save a lightweight recovery snapshot in the autosave directory."""
        autosave_path = cls._compute_autosave_path(document.id, source_path)
        success, _ = cls.save_document(document, autosave_path, create_backup=False)
        return autosave_path if success else None

    @classmethod
    def get_recoverable_autosave(
        cls,
        source_path: Path | str | None = None,
        doc_id: str | None = None,
    ) -> tuple[Path | None, dict[str, Any] | None]:
        """Check if an autosave snapshot exists that is newer than the saved file.

        Returns (autosave_path, metadata) if recoverable, else (None, None).
        """
        autosave_dir = cls.get_autosave_dir()
        if not autosave_dir.exists():
            return None, None

        candidate_paths: list[Path] = []
        if source_path:
            clean_stem = Path(source_path).stem
            candidate_paths.extend(autosave_dir.glob(f"{clean_stem}_*.autosave.mwb"))
        elif doc_id:
            candidate_paths.extend(autosave_dir.glob(f"*{doc_id[:8]}*.autosave.mwb"))
        else:
            candidate_paths.extend(autosave_dir.glob("*.autosave.mwb"))

        if not candidate_paths:
            return None, None

        # Sort by modification time, newest first
        candidate_paths.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        newest = candidate_paths[0]

        # If comparing against an existing saved file
        if source_path and Path(source_path).exists():
            src_mtime = Path(source_path).stat().st_mtime
            auto_mtime = newest.stat().st_mtime
            if auto_mtime <= src_mtime:
                # Autosave is older than or equal to saved file; no recovery needed
                return None, None

        meta = cls.get_document_metadata(newest)
        return newest, meta

    @classmethod
    def discard_autosave(cls, source_path: Path | str | None = None, doc_id: str | None = None) -> bool:
        """Clean up matching autosave snapshots once saved or discarded."""
        autosave_dir = cls.get_autosave_dir()
        if not autosave_dir.exists():
            return False

        to_delete: list[Path] = []
        if source_path:
            clean_stem = Path(source_path).stem
            to_delete.extend(autosave_dir.glob(f"{clean_stem}_*.autosave.mwb"))
        elif doc_id:
            to_delete.extend(autosave_dir.glob(f"*{doc_id[:8]}*.autosave.mwb"))

        deleted_any = False
        for p in to_delete:
            try:
                p.unlink(missing_ok=True)
                deleted_any = True
            except OSError:
                pass
        return deleted_any
