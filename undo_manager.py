"""
Undo Manager for Project Sentinel
Tracks file operations for reversibility.
"""
import os
import shutil
import json
from datetime import datetime
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any
from pathlib import Path


@dataclass
class UndoRecord:
    """Record of an undoable operation."""
    id: str
    timestamp: str
    operation_type: str  # "file_write", "file_delete", "dir_create"
    target_path: str
    backup_path: Optional[str] = None
    original_content: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: dict) -> "UndoRecord":
        return cls(**data)


class UndoManager:
    """
    Manages undo history for file operations.
    Stores backups and allows reverting changes.
    """
    
    MAX_HISTORY = 50  # Maximum undo records to keep
    
    def __init__(self, backup_dir: str = None):
        self.backup_dir = backup_dir or os.path.join(os.getcwd(), "Sentinel_Sandbox", ".undo_backups")
        self.history_file = os.path.join(self.backup_dir, "undo_history.json")
        self._history: List[UndoRecord] = []
        self._ensure_backup_dir()
        self._load_history()
    
    def _ensure_backup_dir(self):
        """Create backup directory if it doesn't exist."""
        os.makedirs(self.backup_dir, exist_ok=True)
    
    def _load_history(self):
        """Load undo history from disk."""
        try:
            if os.path.exists(self.history_file):
                with open(self.history_file, 'r') as f:
                    data = json.load(f)
                    self._history = [UndoRecord.from_dict(r) for r in data]
        except Exception as e:
            print(f"Warning: Could not load undo history: {e}")
            self._history = []
    
    def _save_history(self):
        """Persist undo history to disk."""
        try:
            with open(self.history_file, 'w') as f:
                json.dump([r.to_dict() for r in self._history], f, indent=2)
        except Exception as e:
            print(f"Warning: Could not save undo history: {e}")
    
    def _generate_id(self) -> str:
        """Generate a unique ID for an undo record."""
        return datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    
    def _prune_history(self):
        """Remove old records if history exceeds maximum."""
        while len(self._history) > self.MAX_HISTORY:
            old_record = self._history.pop(0)
            # Clean up associated backup file
            if old_record.backup_path and os.path.exists(old_record.backup_path):
                try:
                    if os.path.isdir(old_record.backup_path):
                        shutil.rmtree(old_record.backup_path)
                    else:
                        os.remove(old_record.backup_path)
                except Exception:
                    pass
    
    def record_file_write(self, filepath: str, new_content: str) -> Optional[UndoRecord]:
        """
        Record a file write operation. If file exists, backs it up.
        Returns the undo record.
        """
        record_id = self._generate_id()
        abs_path = os.path.abspath(filepath)
        backup_path = None
        original_content = None
        
        # If file already exists, back it up
        if os.path.exists(abs_path):
            try:
                with open(abs_path, 'r', encoding='utf-8', errors='replace') as f:
                    original_content = f.read()
                
                # Create backup
                backup_filename = f"{record_id}_{Path(abs_path).name}"
                backup_path = os.path.join(self.backup_dir, backup_filename)
                shutil.copy2(abs_path, backup_path)
            except Exception as e:
                print(f"Warning: Could not backup file: {e}")
        
        record = UndoRecord(
            id=record_id,
            timestamp=datetime.now().isoformat(),
            operation_type="file_write",
            target_path=abs_path,
            backup_path=backup_path,
            original_content=original_content,
            metadata={"was_new_file": backup_path is None}
        )
        
        self._history.append(record)
        self._prune_history()
        self._save_history()
        
        return record
    
    def record_file_delete(self, filepath: str) -> Optional[UndoRecord]:
        """
        Record a file deletion. Backs up the file before deletion.
        """
        abs_path = os.path.abspath(filepath)
        
        if not os.path.exists(abs_path):
            return None
        
        record_id = self._generate_id()
        
        try:
            # Backup the file
            backup_filename = f"{record_id}_{Path(abs_path).name}"
            backup_path = os.path.join(self.backup_dir, backup_filename)
            shutil.copy2(abs_path, backup_path)
        except Exception as e:
            print(f"Warning: Could not backup file before delete: {e}")
            return None
        
        record = UndoRecord(
            id=record_id,
            timestamp=datetime.now().isoformat(),
            operation_type="file_delete",
            target_path=abs_path,
            backup_path=backup_path,
            metadata={}
        )
        
        self._history.append(record)
        self._prune_history()
        self._save_history()
        
        return record
    
    def undo_last(self) -> tuple[bool, str]:
        """
        Undo the most recent operation.
        Returns (success, message).
        """
        if not self._history:
            return False, "No operations to undo"
        
        record = self._history.pop()
        
        try:
            if record.operation_type == "file_write":
                if record.metadata.get("was_new_file"):
                    # File was newly created, delete it
                    if os.path.exists(record.target_path):
                        os.remove(record.target_path)
                        return True, f"Removed newly created file: {record.target_path}"
                else:
                    # Restore from backup
                    if record.backup_path and os.path.exists(record.backup_path):
                        shutil.copy2(record.backup_path, record.target_path)
                        os.remove(record.backup_path)
                        return True, f"Restored file: {record.target_path}"
                    elif record.original_content is not None:
                        with open(record.target_path, 'w', encoding='utf-8') as f:
                            f.write(record.original_content)
                        return True, f"Restored file content: {record.target_path}"
            
            elif record.operation_type == "file_delete":
                # Restore deleted file from backup
                if record.backup_path and os.path.exists(record.backup_path):
                    shutil.copy2(record.backup_path, record.target_path)
                    os.remove(record.backup_path)
                    return True, f"Restored deleted file: {record.target_path}"
            
            return False, "Could not undo operation: backup not found"
        
        except Exception as e:
            return False, f"Undo failed: {str(e)}"
        finally:
            self._save_history()
    
    def undo_by_id(self, record_id: str) -> tuple[bool, str]:
        """Undo a specific operation by its ID."""
        for i, record in enumerate(self._history):
            if record.id == record_id:
                self._history.pop(i)
                # Re-add to end temporarily so undo_last can process it
                self._history.append(record)
                return self.undo_last()
        
        return False, f"Record not found: {record_id}"
    
    def get_history(self, limit: int = 10) -> List[UndoRecord]:
        """Get recent undo history."""
        return list(reversed(self._history[-limit:]))
    
    def clear_history(self):
        """Clear all undo history and backups."""
        for record in self._history:
            if record.backup_path and os.path.exists(record.backup_path):
                try:
                    os.remove(record.backup_path)
                except Exception:
                    pass
        
        self._history = []
        self._save_history()
    
    @property
    def can_undo(self) -> bool:
        """Check if there are operations to undo."""
        return len(self._history) > 0
    
    @property
    def undo_count(self) -> int:
        """Number of operations in undo history."""
        return len(self._history)


# Global undo manager instance
undo_manager = UndoManager()
