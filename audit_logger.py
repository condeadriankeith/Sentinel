import json
import datetime
import os
import logging
from typing import Any, Optional

# Configure local file logging
logging.basicConfig(
    filename='sentinel_audit.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)


class TranscriptLogger:
    """
    Ephemeral memory tier - writes to JSONL for current session transcript.
    Format: {"timestamp": "...", "role": "...", "event": "...", "content": "..."}
    """
    
    def __init__(self, transcript_path: str = 'logs/transcript.jsonl'):
        self.transcript_path = transcript_path
        self._ensure_dir()
    
    def _ensure_dir(self):
        """Ensure the logs directory exists."""
        dir_path = os.path.dirname(self.transcript_path)
        if dir_path:
            os.makedirs(dir_path, exist_ok=True)
    
    def log(self, role: str, event: str, content: Any, metadata: Optional[dict] = None):
        """
        Log an event to the transcript.
        
        Args:
            role: "user", "assistant", or "system"
            event: "text", "tool_use", "tool_result", "thought", "error"
            content: The content of the log entry
            metadata: Optional additional metadata
        """
        entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "role": role,
            "event": event,
            "content": str(content) if not isinstance(content, str) else content
        }
        
        if metadata:
            entry["metadata"] = metadata
        
        try:
            with open(self.transcript_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(entry, ensure_ascii=False) + '\n')
        except Exception as e:
            logging.error(f"Failed to write to transcript: {e}")
    
    def read_recent(self, n: int = 50) -> list:
        """Read the last N entries from the transcript."""
        if not os.path.exists(self.transcript_path):
            return []
        
        entries = []
        try:
            with open(self.transcript_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                for line in lines[-n:]:
                    try:
                        entries.append(json.loads(line.strip()))
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            logging.error(f"Failed to read transcript: {e}")
        
        return entries
    
    def clear(self):
        """Clear the transcript (for new sessions)."""
        try:
            if os.path.exists(self.transcript_path):
                os.remove(self.transcript_path)
            self._ensure_dir()
        except Exception as e:
            logging.error(f"Failed to clear transcript: {e}")


class AuditLogger:
    """
    Main audit logger that supports both legacy SQLite format and new JSONL transcript.
    Maintains backward compatibility while adding the two-tiered memory system.
    """
    
    def __init__(self, transcript_path: str = 'logs/transcript.jsonl'):
        """
        Initialize the audit logger with JSONL transcript support.
        """
        self.transcript = TranscriptLogger(transcript_path)
    
    def log_event(self, event_type: str, details: Any):
        """
        Logs an event to both the JSONL transcript and the local text log file.
        
        Args:
            event_type (str): The category of the event (e.g., 'USER_QUERY', 'GEMINI_PLAN', 'EXECUTION').
            details (Any): The content or details of the log. Converted to string for storage.
        """
        details_str = str(details)
        
        # Determine role and event type for transcript
        role = "system"
        event = "text"
        
        if event_type in ["USER_QUERY", "USER_INPUT"]:
            role = "user"
            event = "text"
        elif event_type in ["GEMINI_RAW_RESPONSE", "GEMINI_STREAM_RESPONSE", "GEMINI_PLAN"]:
            role = "assistant"
            event = "thought"
        elif event_type in ["EXECUTION", "EXEC_CMD_ATTEMPT", "LANE_EXECUTE"]:
            role = "assistant"
            event = "tool_use"
        elif event_type in ["TOOL_RESULT", "LANE_COMPLETE"]:
            role = "system"
            event = "tool_result"
        elif "ERROR" in event_type:
            role = "system"
            event = "error"
        
        # 1. Log to JSONL transcript
        self.transcript.log(
            role=role,
            event=event,
            content=details_str,
            metadata={"event_type": event_type}
        )
        
        # 2. Log to Text File (for backward compatibility)
        logging.info(f"[{event_type}] {details_str}")
    
    def get_recent_transcript(self, n: int = 50) -> list:
        """Get recent transcript entries for context."""
        return self.transcript.read_recent(n)
    
    def start_new_session(self):
        """Start a fresh session by clearing the transcript."""
        self.transcript.clear()
        self.log_event("SESSION_START", "New session started")


# Global instance for easy import
audit_logger = AuditLogger()
