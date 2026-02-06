import sqlite3
import datetime
import os
import logging
from typing import Any

# Configure local file logging
logging.basicConfig(
    filename='sentinel_audit.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

class AuditLogger:
    def __init__(self, db_path: str = 'audit.db'):
        """
        Initialize the audit logger with a connection to the SQLite database.
        Creates the table if it doesn't exist.
        """
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Creates the audit table if it does not exist."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details TEXT NOT NULL
                )
            ''')
            conn.commit()
            conn.close()
        except sqlite3.Error as e:
            logging.error(f"Failed to initialize database: {e}")

    def log_event(self, event_type: str, details: Any):
        """
        Logs an event to both the SQLite database and the local text log file.
        
        Args:
            event_type (str): The category of the event (e.g., 'USER_QUERY', 'GEMINI_PLAN', 'EXECUTION').
            details (Any): The content or details of the log. Converted to string for storage.
        """
        timestamp = datetime.datetime.now().isoformat()
        details_str = str(details)

        # 1. Log to SQLite
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO audit_log (timestamp, event_type, details)
                VALUES (?, ?, ?)
            ''', (timestamp, event_type, details_str))
            conn.commit()
            conn.close()
        except sqlite3.Error as e:
            logging.error(f"Failed to write to database: {e}")

        # 2. Log to Text File
        logging.info(f"[{event_type}] {details_str}")

# Global instance for easy import
audit_logger = AuditLogger()
