import sys
import threading
import json
import re
import os
import asyncio
import requests
from datetime import datetime
from PyQt6.QtWidgets import (QApplication, QWidget, QLineEdit, QVBoxLayout, QLabel, 
                             QScrollArea, QFrame, QPushButton, QHBoxLayout, QMessageBox, 
                             QGraphicsDropShadowEffect, QTextBrowser, QSizePolicy, QProgressBar,
                             QGraphicsOpacityEffect, QDialog, QCheckBox, QSystemTrayIcon,
                             QMenu, QListWidget, QListWidgetItem, QTabWidget, QFileDialog,
                             QSplitter, QComboBox)
from PyQt6.QtCore import Qt, pyqtSignal, QObject, QTimer, QSize, QThread, pyqtSlot, QPropertyAnimation, QEasingCurve, QPoint, QRectF
from PyQt6.QtGui import QColor, QLinearGradient, QRadialGradient, QBrush, QPalette, QFont, QIcon, QAction, QDesktopServices, QTextCursor, QShortcut, QKeySequence, QPainter, QPainterPath
from PyQt6.QtCore import QUrl

# Conditional imports - support both standalone and gateway modes
try:
    from orchestrator_agent import OrchestratorAgent
    from executor_agent import SecurityValidator, Toolkit
    STANDALONE_AVAILABLE = True
except ImportError:
    STANDALONE_AVAILABLE = False

from audit_logger import audit_logger
from themes import THEMES, get_theme, DARK_THEME, LIGHT_THEME, NEO_THEME, DEFAULT_THEME
from prompt_templates import ALL_TEMPLATES, get_all_categories, get_templates_by_category
from undo_manager import undo_manager


# ============================================================================
# Gateway Client for distributed mode
# ============================================================================

class GatewayClient:
    """
    Client for communicating with the Sentinel Gateway server.
    Supports both HTTP REST calls and WebSocket streaming.
    """
    
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.session_id = None
        self._connected = False
    
    def is_available(self) -> bool:
        """Check if the Gateway server is reachable."""
        try:
            response = requests.get(f"{self.base_url}/", timeout=2)
            return response.status_code == 200
        except:
            return False
    
    def start_session(self) -> str:
        """Start a new session with the Gateway."""
        try:
            response = requests.post(f"{self.base_url}/session/start", timeout=5)
            if response.status_code == 200:
                data = response.json()
                self.session_id = data.get("session_id")
                self._connected = True
                return self.session_id
        except Exception as e:
            audit_logger.log_event("GATEWAY_ERROR", f"Failed to start session: {e}")
        return None
    
    def send_query(self, query: str) -> dict:
        """Send a query to the Gateway and get the response."""
        try:
            response = requests.post(
                f"{self.base_url}/chat",
                json={"query": query, "session_id": self.session_id},
                timeout=60
            )
            if response.status_code == 200:
                return response.json()
        except Exception as e:
            audit_logger.log_event("GATEWAY_ERROR", f"Chat request failed: {e}")
        return {"thought": "Failed to communicate with Gateway", "actions": [], "status": "error"}
    
    def get_queue_status(self) -> dict:
        """Get the current Lane Queue status."""
        try:
            response = requests.get(f"{self.base_url}/queue/status", timeout=5)
            if response.status_code == 200:
                return response.json()
        except:
            pass
        return {"queue_size": 0, "write_pending": False, "current_task": None}
    
    def consolidate_memory(self) -> str:
        """Trigger memory consolidation on the Gateway."""
        try:
            response = requests.post(f"{self.base_url}/memory/consolidate", timeout=30)
            if response.status_code == 200:
                return response.json().get("result", "Memory consolidated")
        except Exception as e:
            return f"Failed: {e}"
        return "Failed to consolidate memory"


class GatewayWorker(QThread):
    """Worker thread for Gateway communication."""
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)
    stream_signal = pyqtSignal(str)
    
    def __init__(self, gateway_client: GatewayClient, query: str):
        super().__init__()
        self.gateway = gateway_client
        self.query = query
    
    def run(self):
        try:
            # Stream a "thinking" message
            self.stream_signal.emit("Connecting to Gateway...")
            
            # Send query to gateway
            result = self.gateway.send_query(self.query)
            
            # Stream the thought
            self.stream_signal.emit(f"\n{result.get('thought', '')}")
            
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


# ============================================================================
# Original Async Worker Thread (for standalone mode)
# ============================================================================

class AIWorker(QThread):
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)
    stream_signal = pyqtSignal(str)

    def __init__(self, orchestrator, query, history):
        super().__init__()
        self.orchestrator = orchestrator
        self.query = query
        self.history = history

    def run(self):
        try:
            def callback(chunk):
                self.stream_signal.emit(chunk)

            plan = self.orchestrator.generate_plan_stream(self.query, stream_callback=callback, history=self.history)
            self.finished.emit(plan)
        except Exception as e:
            self.error.emit(str(e))

# --- Custom Components ---

class HistoryInput(QLineEdit):
    """Input field with command history support (Up/Down arrows)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.history = []
        self.history_index = -1
        self.setPlaceholderText("Ask Sentinel...")

    def add_to_history(self, text):
        if text and (not self.history or self.history[-1] != text):
            self.history.append(text)
        self.history_index = len(self.history)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Up:
            if self.history and self.history_index > 0:
                self.history_index -= 1
                self.setText(self.history[self.history_index])
        elif event.key() == Qt.Key.Key_Down:
            if self.history_index < len(self.history) - 1:
                self.history_index += 1
                self.setText(self.history[self.history_index])
            else:
                self.history_index = len(self.history)
                self.clear()
        else:
            super().keyPressEvent(event)

class GradientBar(QFrame):
    """A colorful gradient branding line."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)
    
    def paintEvent(self, event):
        painter = QPainter(self)
        grad = QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0.0, QColor("#FF6464")) # Red
        grad.setColorAt(0.5, QColor("#A46DD6")) # Purple
        grad.setColorAt(1.0, QColor("#47C9FF")) # Blue
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(self.rect())


class GradientOrb(QWidget):
    """Animated soft gradient orb - Neo AI style."""
    def __init__(self, parent=None, colors=None):
        super().__init__(parent)
        self.setFixedSize(120, 120)
        self.colors = colors or {"orb_start": "#FDBA74", "orb_end": "#F97316"}
        self.pulse_value = 0.0
        self.pulse_direction = 1
        
        # Pulse animation timer
        self.pulse_timer = QTimer(self)
        self.pulse_timer.timeout.connect(self.update_pulse)
        self.pulse_timer.start(50)  # 20 FPS
    
    def set_colors(self, colors):
        self.colors = colors
        self.update()
    
    def update_pulse(self):
        self.pulse_value += 0.03 * self.pulse_direction
        if self.pulse_value >= 1.0:
            self.pulse_direction = -1
        elif self.pulse_value <= 0.0:
            self.pulse_direction = 1
        self.update()
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Calculate pulse effect
        pulse_offset = self.pulse_value * 5
        center_x = self.width() / 2
        center_y = self.height() / 2
        radius = min(self.width(), self.height()) / 2 - 10 + pulse_offset
        
        # Outer glow (soft)
        for i in range(3):
            glow_radius = radius + (3 - i) * 15
            glow_color = QColor(self.colors.get("orb_end", "#F97316"))
            glow_color.setAlpha(int(20 * (i + 1)))
            painter.setBrush(QBrush(glow_color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(
                center_x - glow_radius,
                center_y - glow_radius,
                glow_radius * 2,
                glow_radius * 2
            ))
        
        # Main orb with radial gradient
        grad = QRadialGradient(center_x, center_y - radius * 0.3, radius * 1.2)
        grad.setColorAt(0.0, QColor(self.colors.get("orb_start", "#FDBA74")))
        grad.setColorAt(0.5, QColor(self.colors.get("orb_end", "#F97316")))
        grad.setColorAt(1.0, QColor(self.colors.get("orb_end", "#F97316")).darker(110))
        
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(
            center_x - radius,
            center_y - radius,
            radius * 2,
            radius * 2
        ))
        
        # Inner highlight (soft white glow at top)
        highlight = QRadialGradient(center_x - radius * 0.2, center_y - radius * 0.3, radius * 0.6)
        highlight.setColorAt(0.0, QColor(255, 255, 255, 80))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(highlight))
        painter.drawEllipse(QRectF(
            center_x - radius * 0.8,
            center_y - radius * 0.8,
            radius * 1.2,
            radius * 1.0
        ))

class ToastNotification(QWidget):
    """A floating, fading notification message."""
    def __init__(self, parent, message, duration=3000):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.SubWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        layout = QHBoxLayout()
        layout.setContentsMargins(15, 10, 15, 10)
        self.setLayout(layout)
        
        self.label = QLabel(message)
        self.label.setStyleSheet("color: white; font-weight: bold; font-size: 13px;")
        layout.addWidget(self.label)
        
        self.setStyleSheet("""
            QWidget {
                background-color: rgba(30, 30, 30, 230);
                border: 1px solid #444;
                border-radius: 20px;
            }
        """)

        # Opacity Effect for fading
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        
        # Animation
        self.anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.anim.setDuration(500)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        
        # Timer to fade out
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.fade_out)
        self.timer.start(duration)
        
        self.anim.start()
        self.show()
        self.adjustSize()

    def fade_out(self):
        self.anim.setDirection(QPropertyAnimation.Direction.Backward)
        self.anim.finished.connect(self.close)
        self.anim.start()

class PlanReviewDialog(QDialog):
    """Dialog for user to review and confirm AI actions."""
    def __init__(self, parent, thought, actions, theme_colors):
        super().__init__(parent)
        self.setWindowTitle("Plan Review")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(500, 400)
        
        self.actions = actions
        self.selected_actions = [] 
        self.colors = theme_colors
        
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)
        
        # Container
        container = QFrame()
        container.setObjectName("container")
        container.setStyleSheet(f"""
            QFrame#container {{
                background-color: {self.colors['background']};
                border: 1px solid {self.colors['border']};
                border-radius: 8px;
            }}
            QLabel {{ color: {self.colors['foreground']}; }}
            QCheckBox {{ color: {self.colors['foreground']}; font-size: 13px; }}
            QCheckBox::indicator {{ width: 18px; height: 18px; }}
        """)
        
        # Shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0,0,0,150))
        container.setGraphicsEffect(shadow)
        
        layout.addWidget(container)
        
        inner_layout = QVBoxLayout(container)
        inner_layout.setContentsMargins(20, 20, 20, 20)
        
        # Header
        title = QLabel("Plan Review")
        title.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {self.colors['accent_secondary']};")
        inner_layout.addWidget(title)
        
        # Thought
        thought_box = QTextBrowser()
        thought_box.setMarkdown(f"**Brain**: {thought}")
        thought_box.setStyleSheet(f"background: transparent; border: none; color: {self.colors['foreground']}; font-style: italic;")
        thought_box.setMaximumHeight(80)
        inner_layout.addWidget(thought_box)
        
        inner_layout.addWidget(QLabel("Proposed Actions:"))
        
        # Actions List
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"background: {self.colors['input_bg']}; border: 1px solid {self.colors['border']}; border-radius: 4px;")
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        
        self.checks = []
        for i, action in enumerate(actions):
            # Format action nicely
            desc = f"<b>{action['type']}</b>"
            params = action.get('params', {})
            if 'command' in params:
                desc += f": <code>{params['command']}</code>"
            elif 'filepath' in params:
                 desc += f": {params['filepath']}"
            elif 'path' in params:
                 desc += f": {params['path']}"
            
            check = QCheckBox()
            check.setText(f"Action {i+1}")
            
            row = QHBoxLayout()
            row.addWidget(check)
            
            lbl = QLabel(desc)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size: 12px; margin-left: 5px;")
            row.addWidget(lbl, 1)
            
            frame = QFrame()
            frame.setLayout(row)
            scroll_layout.addWidget(frame)
            
            check.setChecked(True)
            self.checks.append(check)
            
        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        inner_layout.addWidget(scroll)
        
        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self.btn_cancel = QPushButton("Cancel Loop")
        self.btn_cancel.setStyleSheet("background-color: #442222; color: #ffaaaa; border: 1px solid #663333;")
        self.btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancel)
        
        self.btn_exec = QPushButton("Execute Selected")
        self.btn_exec.setStyleSheet("background-color: #224422; color: #aaffaa; border: 1px solid #336633;")
        self.btn_exec.clicked.connect(self.accept_plan)
        btn_layout.addWidget(self.btn_exec)
        
        inner_layout.addLayout(btn_layout)
        
    def accept_plan(self):
        self.selected_actions = []
        for i, check in enumerate(self.checks):
            if check.isChecked():
                self.selected_actions.append(self.actions[i])
        self.accept()


class AuditLogDialog(QDialog):
    """In-app audit log viewer."""
    def __init__(self, parent, theme_colors):
        super().__init__(parent)
        self.setWindowTitle("Audit Log Viewer")
        self.resize(700, 500)
        self.colors = theme_colors
        
        layout = QVBoxLayout(self)
        
        # Controls
        controls = QHBoxLayout()
        
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All Events", "USER_QUERY", "GEMINI_STREAM_RESPONSE", 
                                    "EXEC_CMD_ATTEMPT", "SECURITY_BLOCK", "SECURITY_WARNING"])
        self.filter_combo.currentTextChanged.connect(self.refresh_logs)
        controls.addWidget(QLabel("Filter:"))
        controls.addWidget(self.filter_combo)
        
        controls.addStretch()
        
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_logs)
        controls.addWidget(refresh_btn)
        
        layout.addLayout(controls)
        
        # Log display
        self.log_browser = QTextBrowser()
        self.log_browser.setStyleSheet(f"""
            QTextBrowser {{
                background-color: {self.colors['input_bg']};
                color: {self.colors['foreground']};
                font-family: 'Consolas', monospace;
                font-size: 12px;
                border: 1px solid {self.colors['border']};
            }}
        """)
        layout.addWidget(self.log_browser)
        
        self.refresh_logs()
    
    def refresh_logs(self):
        """Load and display audit logs."""
        filter_type = self.filter_combo.currentText()
        
        try:
            import sqlite3
            conn = sqlite3.connect('audit.db')
            cursor = conn.cursor()
            
            if filter_type == "All Events":
                cursor.execute("SELECT timestamp, event_type, details FROM audit_log ORDER BY id DESC LIMIT 100")
            else:
                cursor.execute("SELECT timestamp, event_type, details FROM audit_log WHERE event_type = ? ORDER BY id DESC LIMIT 100", (filter_type,))
            
            rows = cursor.fetchall()
            conn.close()
            
            html = "<style>pre { white-space: pre-wrap; word-wrap: break-word; }</style>"
            for ts, event_type, details in rows:
                color = self.colors['foreground']
                if "BLOCK" in event_type or "ERROR" in event_type:
                    color = self.colors['warning']
                elif "WARNING" in event_type:
                    color = "#FFA500"
                elif "QUERY" in event_type:
                    color = self.colors['accent']
                
                # Truncate long details
                short_details = details[:200] + "..." if len(details) > 200 else details
                html += f"<p><b style='color:{color}'>[{event_type}]</b> <span style='color:#888'>{ts[:19]}</span><br/><pre>{short_details}</pre></p>"
            
            self.log_browser.setHtml(html)
            
        except Exception as e:
            self.log_browser.setPlainText(f"Error loading logs: {e}")


class PromptTemplateDialog(QDialog):
    """Dialog for selecting prompt templates."""
    template_selected = pyqtSignal(str)
    
    def __init__(self, parent, theme_colors):
        super().__init__(parent)
        self.setWindowTitle("Quick Commands")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(400, 450)
        self.colors = theme_colors
        
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)
        
        container = QFrame()
        container.setObjectName("container")
        container.setStyleSheet(f"""
            QFrame#container {{
                background-color: {self.colors['background']};
                border: 1px solid {self.colors['border']};
                border-radius: 8px;
            }}
        """)
        
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0,0,0,150))
        container.setGraphicsEffect(shadow)
        
        layout.addWidget(container)
        
        inner_layout = QVBoxLayout(container)
        inner_layout.setContentsMargins(15, 15, 15, 15)
        
        # Header
        header = QHBoxLayout()
        title = QLabel("⚡ Quick Commands")
        title.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {self.colors['accent']};")
        header.addWidget(title)
        header.addStretch()
        
        close_btn = QPushButton("✕")
        close_btn.setStyleSheet("background: transparent; font-size: 14px; color: #888;")
        close_btn.clicked.connect(self.close)
        header.addWidget(close_btn)
        inner_layout.addLayout(header)
        
        # Category tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(f"""
            QTabWidget::pane {{ border: 1px solid {self.colors['border']}; background: {self.colors['input_bg']}; }}
            QTabBar::tab {{ background: {self.colors['background']}; color: {self.colors['foreground']}; padding: 6px 12px; }}
            QTabBar::tab:selected {{ background: {self.colors['border']}; }}
        """)
        
        for category in get_all_categories():
            tab = QWidget()
            tab_layout = QVBoxLayout(tab)
            
            templates = get_templates_by_category(category)
            for template in templates:
                btn = QPushButton(f"{template.icon} {template.name}")
                btn.setToolTip(template.description)
                btn.setStyleSheet(f"""
                    QPushButton {{
                        text-align: left;
                        padding: 10px;
                        margin: 2px;
                        background: {self.colors['input_bg']};
                        color: {self.colors['foreground']};
                        border: 1px solid {self.colors['border']};
                        border-radius: 4px;
                    }}
                    QPushButton:hover {{
                        background: {self.colors['border']};
                    }}
                """)
                btn.clicked.connect(lambda checked, p=template.prompt: self.select_template(p))
                tab_layout.addWidget(btn)
            
            tab_layout.addStretch()
            self.tabs.addTab(tab, category)
        
        inner_layout.addWidget(self.tabs)
    
    def select_template(self, prompt):
        self.template_selected.emit(prompt)
        self.close()


class ActionHistoryPanel(QWidget):
    """Panel showing recent actions."""
    def __init__(self, parent, theme_colors):
        super().__init__(parent)
        self.colors = theme_colors
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        header = QHBoxLayout()
        title = QLabel("📜 Action History")
        title.setStyleSheet(f"color: {self.colors['foreground']}; font-weight: bold;")
        header.addWidget(title)
        
        clear_btn = QPushButton("Clear")
        clear_btn.setStyleSheet("padding: 2px 8px; font-size: 10px;")
        clear_btn.clicked.connect(self.clear_history)
        header.addWidget(clear_btn)
        
        layout.addLayout(header)
        
        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet(f"""
            QListWidget {{
                background-color: {self.colors['input_bg']};
                border: 1px solid {self.colors['border']};
                color: {self.colors['foreground']};
            }}
            QListWidget::item {{
                padding: 5px;
                border-bottom: 1px solid {self.colors['border']};
            }}
        """)
        layout.addWidget(self.list_widget)
        
        self.actions = []
    
    def add_action(self, action_type: str, details: str, result: str = ""):
        timestamp = datetime.now().strftime("%H:%M:%S")
        item_text = f"[{timestamp}] {action_type}: {details[:40]}..."
        
        item = QListWidgetItem(item_text)
        item.setToolTip(f"{action_type}\n{details}\n\nResult: {result}")
        
        # Color based on action type
        if "Error" in result or "blocked" in result.lower():
            item.setForeground(QColor(self.colors['warning']))
        elif "Success" in result:
            item.setForeground(QColor(self.colors['success']))
        
        self.list_widget.insertItem(0, item)
        self.actions.insert(0, {"type": action_type, "details": details, "result": result, "time": timestamp})
        
        # Keep only last 50 items
        while self.list_widget.count() > 50:
            self.list_widget.takeItem(self.list_widget.count() - 1)
            self.actions.pop()
    
    def clear_history(self):
        self.list_widget.clear()
        self.actions = []


# --- Main Window ---
class SentinelOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.current_theme_name = DEFAULT_THEME
        self.current_theme = get_theme(DEFAULT_THEME)
        self.init_backend()
        self.init_ui()
        self.init_tray()
        self.init_shortcuts()
        self.is_minimized_mode = False
        self.conversation_history = []
        self.loop_steps = 0
        self.MAX_AUTO_STEPS = 15
        self.stop_requested = False
        self.center_on_screen()

    def init_backend(self):
        """
        Initialize backend - supports two modes:
        1. Gateway Mode: Connect to sentinel_gateway.py server (distributed)
        2. Standalone Mode: Direct local execution (legacy)
        
        Tries Gateway first, falls back to Standalone if unavailable.
        """
        self.gateway_mode = False
        self.gateway_client = None
        self.orchestrator = None
        self.validator = None
        self.toolkit = None
        self.is_admin = False
        
        # Try Gateway mode first
        try:
            self.gateway_client = GatewayClient()
            if self.gateway_client.is_available():
                session_id = self.gateway_client.start_session()
                if session_id:
                    self.gateway_mode = True
                    audit_logger.log_event("MODE", f"Gateway mode active, session: {session_id}")
                    # In gateway mode, we don't need local admin check
                    self.is_admin = False
                    return
        except Exception as e:
            audit_logger.log_event("GATEWAY_FALLBACK", f"Gateway unavailable: {e}")
        
        # Fallback to Standalone mode
        if STANDALONE_AVAILABLE:
            try:
                self.orchestrator = OrchestratorAgent()
                self.validator = SecurityValidator()
                self.toolkit = Toolkit(self.validator)
                self.is_admin = self.toolkit.is_admin()
                
                # Start the Puter.js browser bridge
                from orchestrator_agent import init_bridge_sync
                print("[Sentinel] Starting Puter.js browser bridge...")
                init_bridge_sync()
                
                audit_logger.log_event("MODE", "Standalone mode active with Puter.js bridge")
            except Exception as e:
                QMessageBox.critical(self, "Startup Error", f"Backend Init Failed: {e}")
                sys.exit(1)
        else:
            QMessageBox.critical(self, "Startup Error", 
                "No backend available!\n\n"
                "Either start the Gateway server (python sentinel_gateway.py)\n"
                "or ensure orchestrator_agent.py and executor_agent.py are present.")
            sys.exit(1)


    def init_tray(self):
        """Initialize system tray icon."""
        self.tray_icon = QSystemTrayIcon(self)
        
        # Create icon (using a simple colored icon)
        from PyQt6.QtGui import QPixmap, QPainter
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setBrush(QColor("#47C9FF"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(4, 4, 24, 24)
        painter.end()
        
        self.tray_icon.setIcon(QIcon(pixmap))
        self.tray_icon.setToolTip("Sentinel - AI Assistant")
        
        # Tray menu
        tray_menu = QMenu()
        
        show_action = QAction("Show/Hide", self)
        show_action.triggered.connect(self.toggle_visibility)
        tray_menu.addAction(show_action)
        
        tray_menu.addSeparator()
        
        theme_action = QAction("Toggle Theme", self)
        theme_action.triggered.connect(self.toggle_theme)
        tray_menu.addAction(theme_action)
        
        tray_menu.addSeparator()
        
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.quit_app)
        tray_menu.addAction(quit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.tray_activated)
        self.tray_icon.show()
    
    def init_shortcuts(self):
        """Initialize keyboard shortcuts."""
        # Toggle visibility with Ctrl+Alt+S
        self.shortcut_toggle = QShortcut(QKeySequence("Ctrl+Alt+S"), self)
        self.shortcut_toggle.activated.connect(self.toggle_visibility)
        
        # Quick commands with Ctrl+K
        self.shortcut_templates = QShortcut(QKeySequence("Ctrl+K"), self)
        self.shortcut_templates.activated.connect(self.show_templates_dialog)
        
        # Undo with Ctrl+Z
        self.shortcut_undo = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.shortcut_undo.activated.connect(self.perform_undo)

    def init_ui(self):
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.apply_theme(self.current_theme_name)

        # Main Layout
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(10, 10, 10, 10)
        self.setLayout(main_layout)

        # -- Container (The visible "card") --
        self.container = QWidget()
        self.container.setObjectName("container")
        
        # Shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(25)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 5)
        self.container.setGraphicsEffect(shadow)

        main_layout.addWidget(self.container)

        # -- Inner Layout of the Card --
        self.card_layout = QVBoxLayout(self.container)
        self.card_layout.setContentsMargins(0, 0, 0, 0)
        self.card_layout.setSpacing(0)

        # 1. Header / Grab Bar
        self.header_frame = QFrame()
        self.header_frame.setStyleSheet("background-color: transparent;")
        self.header_frame.setFixedHeight(30)
        header_layout = QHBoxLayout(self.header_frame)
        header_layout.setContentsMargins(10, 5, 10, 0)
        
        # Title / Badge
        self.title_label = QLabel("SENTINEL")
        self.update_title_badge()
        
        header_layout.addWidget(self.title_label)
        header_layout.addStretch()

        # Window Controls
        # Step indicator
        self.step_label = QLabel("")
        self.step_label.setStyleSheet("color: #888; font-size: 10px;")
        header_layout.addWidget(self.step_label)
        
        # Templates Button
        self.btn_templates = QPushButton("⚡")
        self.btn_templates.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_templates.setToolTip("Quick Commands (Ctrl+K)")
        self.btn_templates.setStyleSheet("""
            QPushButton { font-size: 12px; background-color: #333; color: #47C9FF; padding: 2px 8px; }
            QPushButton:hover { background-color: #555; }
        """)
        self.btn_templates.clicked.connect(self.show_templates_dialog)
        header_layout.addWidget(self.btn_templates)

        # Stop Button
        self.btn_stop = QPushButton("Stop")
        self.btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stop.setStyleSheet("""
            QPushButton { font-size: 10px; background-color: #552222; color: #ff9999; padding: 2px 8px; border: 1px solid #883333; }
            QPushButton:hover { background-color: #772222; color: white; }
            QPushButton:disabled { background-color: #333; color: #555; border: none; }
        """)
        self.btn_stop.clicked.connect(self.stop_execution)
        self.btn_stop.setEnabled(False)
        header_layout.addWidget(self.btn_stop)

        # Undo Button
        self.btn_undo = QPushButton("↩")
        self.btn_undo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_undo.setToolTip("Undo Last Action (Ctrl+Z)")
        self.btn_undo.setStyleSheet("""
            QPushButton { font-size: 12px; background-color: #333; color: #aaa; padding: 2px 8px; }
            QPushButton:hover { background-color: #555; color: white; }
            QPushButton:disabled { background-color: #333; color: #444; }
        """)
        self.btn_undo.clicked.connect(self.perform_undo)
        self.update_undo_button()
        header_layout.addWidget(self.btn_undo)

        # Theme Toggle
        self.btn_theme = QPushButton("🌙")
        self.btn_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme.setToolTip("Toggle Theme")
        self.btn_theme.setStyleSheet("""
            QPushButton { font-size: 12px; background-color: #333; color: #aaa; padding: 2px 8px; }
            QPushButton:hover { background-color: #555; }
        """)
        self.btn_theme.clicked.connect(self.toggle_theme)
        header_layout.addWidget(self.btn_theme)

        # Logs Button
        self.btn_logs = QPushButton("Logs")
        self.btn_logs.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_logs.setStyleSheet("""
            QPushButton { font-size: 10px; background-color: #333; color: #aaa; padding: 2px 8px; }
            QPushButton:hover { background-color: #555; color: white; }
        """)
        self.btn_logs.clicked.connect(self.show_audit_dialog)
        header_layout.addWidget(self.btn_logs)

        if not self.is_admin:
            self.btn_admin = QPushButton("Request Admin")
            self.btn_admin.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_admin.setStyleSheet("""
                QPushButton { font-size: 10px; background-color: #333; color: #aaa; padding: 2px 8px; }
                QPushButton:hover { background-color: #FF6464; color: white; }
            """)
            self.btn_admin.clicked.connect(self.request_admin)
            header_layout.addWidget(self.btn_admin)

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.setStyleSheet("""
            QPushButton { font-size: 10px; background-color: #333; color: #aaa; padding: 2px 8px; }
            QPushButton:hover { background-color: #555; color: white; }
        """)
        self.btn_clear.clicked.connect(self.clear_history)
        header_layout.addWidget(self.btn_clear)

        # Export Button
        self.btn_export = QPushButton("📤")
        self.btn_export.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_export.setToolTip("Export Conversation")
        self.btn_export.setStyleSheet("""
            QPushButton { font-size: 12px; background-color: #333; color: #aaa; padding: 2px 8px; }
            QPushButton:hover { background-color: #555; }
        """)
        self.btn_export.clicked.connect(self.export_conversation)
        header_layout.addWidget(self.btn_export)

        # Minimize to tray
        self.btn_minimize = QPushButton("—")
        self.btn_minimize.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_minimize.setStyleSheet("background: transparent; color: #666; font-size: 14px; font-weight: bold; padding: 0;")
        self.btn_minimize.clicked.connect(self.minimize_to_tray)
        header_layout.addWidget(self.btn_minimize)

        self.btn_close = QPushButton("✕")
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.setStyleSheet("background: transparent; color: #666; font-size: 14px; font-weight: bold; padding: 0;")
        self.btn_close.clicked.connect(self.close)
        header_layout.addWidget(self.btn_close)

        self.card_layout.addWidget(self.header_frame)

        # 2. Welcome orb area (shown when no output)
        self.welcome_container = QWidget()
        self.welcome_container.setStyleSheet("background: transparent;")
        welcome_layout = QVBoxLayout(self.welcome_container)
        welcome_layout.setContentsMargins(0, 30, 0, 20)
        welcome_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Gradient orb
        self.gradient_orb = GradientOrb(colors=self.current_theme.get("colors", {}))
        welcome_layout.addWidget(self.gradient_orb, alignment=Qt.AlignmentFlag.AlignCenter)
        
        # Welcome message
        self.welcome_label = QLabel("Ask me anything...")
        self.welcome_label.setStyleSheet(f"""
            color: {self.current_theme['colors'].get('foreground_secondary', '#6B7280')};
            font-size: 14px;
            margin-top: 10px;
        """)
        self.welcome_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome_layout.addWidget(self.welcome_label)
        
        self.card_layout.addWidget(self.welcome_container)

        # 3. Input Area (Modern rounded with button)
        input_container = QWidget()
        input_container.setStyleSheet("background: transparent;")
        input_layout = QHBoxLayout(input_container)
        input_layout.setContentsMargins(15, 10, 15, 15)
        input_layout.setSpacing(10)
        
        # Input field
        self.input_field = HistoryInput()
        self.input_field.setPlaceholderText("Ask Sentinel...")
        self.input_field.returnPressed.connect(self.start_processing)
        input_layout.addWidget(self.input_field)
        
        # Send button
        self.btn_send = QPushButton("↑")
        self.btn_send.setObjectName("primary")
        self.btn_send.setFixedSize(40, 40)
        self.btn_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_send.setToolTip("Send message")
        self.btn_send.clicked.connect(self.start_processing)
        input_layout.addWidget(self.btn_send)
        
        self.card_layout.addWidget(input_container)

        # 4. Branding Line (subtle)
        self.gradient = GradientBar()
        self.gradient.setFixedHeight(2)
        self.card_layout.addWidget(self.gradient)

        # 4. Output Area with Action History (Collapsible)
        self.output_container = QWidget()
        self.output_container.setVisible(False)
        self.output_layout = QVBoxLayout(self.output_container)
        self.output_layout.setContentsMargins(10, 10, 10, 10)
        
        # Progress Bar
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(2)
        self.progress.setStyleSheet("QProgressBar { border: none; background: #333; } QProgressBar::chunk { background: #47C9FF; }")
        self.output_layout.addWidget(self.progress)
        self.progress.hide()

        # Splitter for output and action history
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        
        self.output_browser = QTextBrowser()
        self.output_browser.setOpenExternalLinks(True)
        self.splitter.addWidget(self.output_browser)
        
        # Action history panel
        self.action_history = ActionHistoryPanel(self, self.current_theme["colors"])
        self.action_history.setMaximumWidth(250)
        self.splitter.addWidget(self.action_history)
        
        self.splitter.setSizes([400, 200])
        self.output_layout.addWidget(self.splitter)
        
        self.card_layout.addWidget(self.output_container)

    def update_title_badge(self):
        """Update the title badge based on admin status and theme."""
        if self.is_admin:
            self.title_label.setText("SENTINEL [ADMIN]")
            title_style = f"font-weight: bold; color: {self.current_theme['colors']['warning']}; font-size: 11px; letter-spacing: 1px; border: 1px solid {self.current_theme['colors']['warning']}; border-radius: 4px; padding: 2px 5px; background: rgba(255, 100, 100, 0.1);"
        else:
            self.title_label.setText("SENTINEL [SANDBOX]")
            title_style = f"font-weight: bold; color: {self.current_theme['colors']['accent']}; font-size: 11px; letter-spacing: 1px; border: 1px solid {self.current_theme['colors']['accent']}; border-radius: 4px; padding: 2px 5px; background: rgba(71, 201, 255, 0.1);"
        
        self.title_label.setStyleSheet(title_style)

    def update_undo_button(self):
        """Update undo button state."""
        can_undo = undo_manager.can_undo
        self.btn_undo.setEnabled(can_undo)
        if can_undo:
            self.btn_undo.setToolTip(f"Undo Last Action (Ctrl+Z) - {undo_manager.undo_count} available")
        else:
            self.btn_undo.setToolTip("No actions to undo")

    def perform_undo(self):
        """Perform undo of last file operation."""
        success, message = undo_manager.undo_last()
        if success:
            self.show_toast(f"✓ {message}")
            self.action_history.add_action("Undo", message, "Success")
        else:
            self.show_toast(f"✗ {message}")
        self.update_undo_button()

    def apply_theme(self, theme_name: str):
        """Apply a theme to the UI."""
        self.current_theme_name = theme_name
        self.current_theme = get_theme(theme_name)
        self.setStyleSheet(self.current_theme["stylesheet"])
        
        # Update theme button icon
        if hasattr(self, 'btn_theme'):
            if theme_name == "dark":
                self.btn_theme.setText("🌙")
            elif theme_name == "neo":
                self.btn_theme.setText("✨")
            else:
                self.btn_theme.setText("☀️")
        
        # Update title badge
        if hasattr(self, 'title_label'):
            self.update_title_badge()
        
        # Update action history if exists
        if hasattr(self, 'action_history'):
            self.action_history.colors = self.current_theme["colors"]
        
        # Update gradient orb colors
        if hasattr(self, 'gradient_orb'):
            self.gradient_orb.set_colors(self.current_theme.get("colors", {}))
        
        # Update welcome label color
        if hasattr(self, 'welcome_label'):
            self.welcome_label.setStyleSheet(f"""
                color: {self.current_theme['colors'].get('foreground_secondary', '#6B7280')};
                font-size: 14px;
                margin-top: 10px;
            """)

    def toggle_theme(self):
        """Cycle through neo, dark, and light themes."""
        theme_cycle = ["neo", "dark", "light"]
        current_idx = theme_cycle.index(self.current_theme_name) if self.current_theme_name in theme_cycle else 0
        new_idx = (current_idx + 1) % len(theme_cycle)
        new_theme = theme_cycle[new_idx]
        self.apply_theme(new_theme)
        self.show_toast(f"Switched to {new_theme} theme")

    def toggle_visibility(self):
        """Toggle window visibility."""
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.activateWindow()
            self.raise_()
            self.input_field.setFocus()

    def tray_activated(self, reason):
        """Handle tray icon activation."""
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.toggle_visibility()

    def minimize_to_tray(self):
        """Minimize window to system tray."""
        self.hide()
        self.tray_icon.showMessage(
            "Sentinel",
            "Running in background. Use Ctrl+Alt+S to show.",
            QSystemTrayIcon.MessageIcon.Information,
            2000
        )

    def quit_app(self):
        """Quit the application completely."""
        self.tray_icon.hide()
        QApplication.quit()

    def show_templates_dialog(self):
        """Show the prompt templates dialog."""
        dialog = PromptTemplateDialog(self, self.current_theme["colors"])
        dialog.template_selected.connect(self.use_template)
        dialog.exec()

    def use_template(self, prompt: str):
        """Use a selected template."""
        self.input_field.setText(prompt)
        self.input_field.setFocus()

    def show_audit_dialog(self):
        """Show the audit log viewer dialog."""
        dialog = AuditLogDialog(self, self.current_theme["colors"])
        dialog.exec()

    def export_conversation(self):
        """Export conversation history to a file."""
        if not self.conversation_history:
            self.show_toast("No conversation to export")
            return
        
        # Generate filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_filename = f"sentinel_conversation_{timestamp}.md"
        
        filepath, _ = QFileDialog.getSaveFileName(
            self,
            "Export Conversation",
            os.path.join(os.getcwd(), "Sentinel_Sandbox", default_filename),
            "Markdown (*.md);;Text (*.txt);;JSON (*.json)"
        )
        
        if filepath:
            try:
                if filepath.endswith('.json'):
                    content = json.dumps(self.conversation_history, indent=2)
                else:
                    # Markdown format
                    content = "# Sentinel Conversation Export\n\n"
                    content += f"**Exported**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n---\n\n"
                    
                    for msg in self.conversation_history:
                        role = msg.get("role", "unknown").upper()
                        text = msg.get("content", "")
                        content += f"## {role}\n\n{text}\n\n---\n\n"
                
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(content)
                
                self.show_toast(f"Exported to {os.path.basename(filepath)}")
                self.action_history.add_action("Export", filepath, "Success")
            except Exception as e:
                self.show_toast(f"Export failed: {e}")

    def center_on_screen(self):
        screen = QApplication.primaryScreen().availableGeometry()
        w = 750
        h = 100
        x = (screen.width() - w) // 2
        y = screen.height() // 5 
        self.setGeometry(x, y, w, h)

    def open_logs(self):
        """Opens the audit log file."""
        log_file = "sentinel_audit.log"
        if os.path.exists(log_file):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(log_file)))
        else:
            self.show_toast("Log file not found.")

    def show_toast(self, message):
        """Displays a floating toast notification."""
        toast = ToastNotification(self, message)
        x = (self.width() - toast.width()) // 2
        y = self.height() - toast.height() - 20 
        toast.move(x, y)
        toast.show()

    def request_admin(self):
        reply = QMessageBox.question(self, "Request Admin Access", 
            "The application will restart to request Administrator privileges from Windows.\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if reply == QMessageBox.StandardButton.Yes:
            err = self.toolkit.restart_as_admin()
            if err:
                QMessageBox.warning(self, "Error", str(err))

    def stop_execution(self):
        """Interrupts the current autonomous loop."""
        self.stop_requested = True
        self.btn_stop.setEnabled(False)
        self.show_toast("Stopping... current step will finish.")

    def start_processing(self):
        query = self.input_field.text().strip()
        if not query:
            return
        
        if query.lower() in ["exit", "quit"]:
            self.close()
            return
            
        if query.lower() == "/admin":
            if not self.gateway_mode:
                self.request_admin()
            else:
                self.show_toast("Admin mode not available in Gateway mode")
            self.input_field.clear()
            return

        self.input_field.add_to_history(query)
        
        self.loop_steps = 0
        self.stop_requested = False
        
        self.conversation_history.append({"role": "user", "content": query})

        self.input_field.clear()
        self.input_field.setDisabled(True)
        self.btn_stop.setEnabled(True)
        
        self.output_container.setVisible(True)
        self.output_browser.clear()
        
        mode_label = "[Gateway]" if self.gateway_mode else "[Local]"
        self.output_browser.setHtml(f"<span style='color: #888;'><i>{mode_label} Thinking about: {query}...</i></span><br><br>")
        
        self.progress.setRange(0, 0)
        self.progress.setStyleSheet("QProgressBar { border: none; background: #333; } QProgressBar::chunk { background: #47C9FF; }")
        self.progress.show()
        
        self.adjust_height_to_content()

        # Use appropriate worker based on mode
        if self.gateway_mode:
            self.worker = GatewayWorker(self.gateway_client, query)
        else:
            self.worker = AIWorker(self.orchestrator, query, self.conversation_history)
        
        self.worker.stream_signal.connect(self.handle_thinking_stream)
        self.worker.finished.connect(self.handle_plan)
        self.worker.error.connect(self.handle_error)
        self.worker.start()

    def handle_thinking_stream(self, text):
        self.output_browser.moveCursor(self.output_browser.textCursor().MoveOperation.End)
        self.output_browser.insertPlainText(text)
        self.output_browser.ensureCursorVisible()
        
        if self.output_browser.document().lineCount() % 5 == 0:
             self.adjust_height_to_content()

    def handle_plan(self, plan):
        self.progress.hide()
        
        if self.stop_requested:
            self.append_markdown("\n**Loop Stopped by User**.")
            self.finish_interaction()
            return

        thought = plan.get("thought", "Ready to execute.")
        response = plan.get("response")
        status = plan.get("status", "completed")
        
        self.conversation_history.append({"role": "model", "content": json.dumps(plan)}) 

        if response:
            self.append_markdown(f"\n{response}\n")

        status_color = self.current_theme["colors"]["accent"] if status == "working" else self.current_theme["colors"]["accent_secondary"]
        report = f"\n\n---\n### Plan (<span style='color:{status_color}'>{status}</span>)\n_{thought}_\n\n"
        self.append_markdown(report)

        actions = plan.get("actions", [])
        
        pending_actions = []
        for action in actions:
            val_result = self.validator.validate(action)
            
            if not val_result["allowed"]:
                 self.append_markdown(f"\n<span style='color: {self.current_theme['colors']['warning']};'>**BLOCKED**: {action['type']} - {val_result['reason']}</span>")
                 self.action_history.add_action(action['type'], str(action.get('params', {})), f"BLOCKED: {val_result['reason']}")
                 continue

            if self.validator.requires_confirmation(action, val_result):
                pending_actions.append(action)
            else:
                self.execute_single_with_feedback(action)
        
        if pending_actions:
            self.confirm_and_execute_dialog(thought, pending_actions)
        
        # Update step indicator
        self.step_label.setText(f"Step {self.loop_steps + 1}/{self.MAX_AUTO_STEPS}")
        
        if status == "working":
            if self.stop_requested:
                 self.append_markdown("\n**Loop Stopped by User**.")
                 self.finish_interaction()
                 return

            self.loop_steps += 1
            if self.loop_steps > self.MAX_AUTO_STEPS:
                self.append_markdown(f"\n<span style='color: {self.current_theme['colors']['warning']};'>**Safety Limit Reached**: Emergency stop after {self.MAX_AUTO_STEPS} autonomous steps.</span>")
                self.finish_interaction()
                return

            self.show_toast(f"Sentinel is working (Step {self.loop_steps})...")
            QTimer.singleShot(1000, lambda: self.continue_loop("Proceed with the next step based on the previous results. If finished, say so."))
        else:
            self.step_label.setText("")
            self.finish_interaction()

    def continue_loop(self, next_prompt):
        if self.stop_requested:
            self.finish_interaction("**Loop Stopped by User**.")
            return

        self.input_field.setDisabled(True)
        self.output_container.setVisible(True)
        self.progress.setRange(0, 0)
        self.progress.setStyleSheet(f"QProgressBar {{ border: none; background: #333; }} QProgressBar::chunk {{ background: {self.current_theme['colors']['warning']}; }}")
        self.progress.show()
        
        self.conversation_history.append({"role": "user", "content": next_prompt})

        self.worker = AIWorker(self.orchestrator, next_prompt, self.conversation_history)
        self.worker.stream_signal.connect(self.handle_thinking_stream)
        self.worker.finished.connect(self.handle_plan)
        self.worker.error.connect(self.handle_error)
        self.worker.start()

    def execute_single_with_feedback(self, action):
        """Executes action and records result to history."""
        self.append_markdown(f"**Executing**: `{action['type']}`...\n")
        QApplication.processEvents()

        # Track file writes for undo
        if action['type'] == 'file_write':
            filepath = action.get('params', {}).get('filepath') or action.get('params', {}).get('path', '')
            content = action.get('params', {}).get('content', '')
            undo_manager.record_file_write(filepath, content)

        output_log = []
        def on_output(line):
            safe_line = line.replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
            self.output_browser.moveCursor(self.output_browser.textCursor().MoveOperation.End)
            self.output_browser.insertHtml(f"<span style='font-family: Consolas, monospace; color: {self.current_theme['colors']['success']}; font-size: 12px;'>{safe_line}</span>")
            self.output_browser.ensureCursorVisible()
            output_log.append(line)
            QApplication.processEvents()

        res = self.toolkit.execute_action(action, output_callback=on_output)
        
        final_output = "".join(output_log) if output_log else str(res)
        
        # Enhanced Result Rendering
        result_markdown = f"\n<div style='background-color: {self.current_theme['colors']['surface']}; padding: 10px; border-radius: 5px;'>"
        result_markdown += f"<span style='color: {self.current_theme['colors']['success']}; font-weight: bold;'>✅ Result:</span>\n"
        
        if isinstance(res, str):
            if "\n" in res or len(res) > 50:
                result_markdown += f"```\n{res}\n```"
            else:
                result_markdown += f" `{res}`"
        else:
            result_markdown += f"```json\n{json.dumps(res, indent=2)}\n```"
        
        result_markdown += "</div>\n"
        
        self.append_markdown(result_markdown)
        self.adjust_height_to_content()
        
        # Add to action history panel
        self.action_history.add_action(action['type'], str(action.get('params', {}))[:50], res[:100])
        
        # Update undo button
        self.update_undo_button()
        
        self.conversation_history.append({
            "role": "user", 
            "content": f"Action '{action['type']}' Output: {final_output}\nResult: {res}"
        })

    def execute_single_action(self, action):
        """Executes a single action with real-time output streaming to UI."""
        self.append_markdown(f"**Executing**: `{action['type']}`...\n")
        QApplication.processEvents()

        def on_output(line):
            safe_line = line.replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
            self.output_browser.moveCursor(self.output_browser.textCursor().MoveOperation.End)
            self.output_browser.insertHtml(f"<span style='font-family: Consolas, monospace; color: {self.current_theme['colors']['success']}; font-size: 12px;'>{safe_line}</span>")
            self.output_browser.ensureCursorVisible()
            QApplication.processEvents()

        res = self.toolkit.execute_action(action, output_callback=on_output)
        
        self.append_markdown(f"\n*Done.*\n")
        self.adjust_height_to_content()

    def confirm_and_execute_dialog(self, thought, actions):
        """Shows the PlanReviewDialog."""
        dlg = PlanReviewDialog(self, thought, actions, self.current_theme["colors"])
        if dlg.exec() == QDialog.DialogCode.Accepted:
            selected = dlg.selected_actions
            if not selected:
                self.append_markdown("\n**User deselected all actions.**")
                self.finish_interaction()
                return

            self.append_markdown(f"\n---\n**Executing {len(selected)}/{len(actions)} Approved Actions**\n")
            for action in selected:
                self.execute_single_with_feedback(action)
        else:
            self.append_markdown("\n**Plan Cancelled by User**.")
            self.finish_interaction()

    def finish_interaction(self, final_msg=None):
        if final_msg:
            self.append_markdown(final_msg)
        self.input_field.setDisabled(False)
        self.btn_stop.setEnabled(False)
        self.step_label.setText("")
        self.input_field.setFocus()
        self.adjust_height_to_content()

    def handle_error(self, err_msg):
        self.progress.hide()
        self.append_markdown(f"\n<span style='color: {self.current_theme['colors']['warning']};'>**Error**: {err_msg}</span>")
        self.input_field.setDisabled(False)
        self.btn_stop.setEnabled(False)
        self.adjust_height_to_content()

    def append_markdown(self, text):
        """Appends text with better formatting."""
        html = text.replace("\n", "<br>")
        
        html = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', html)
        html = re.sub(r'_(.*?)_', r'<i>\1</i>', html)
        html = re.sub(r'`(.*?)`', r'<span style="font-family: Consolas, monospace; background: #333; padding: 2px;">\1</span>', html)
        html = re.sub(r'### (.*?)<', r'<h3 style="margin: 0; color: ' + self.current_theme["colors"]["accent"] + r';">\1</h3><br>', html)
        html = re.sub(r'### (.*)', r'<h3 style="margin: 0; color: ' + self.current_theme["colors"]["accent"] + r';">\1</h3>', html)

        self.output_browser.moveCursor(self.output_browser.textCursor().MoveOperation.End)
        self.output_browser.insertHtml(html)
        self.output_browser.ensureCursorVisible()

    def update_output(self, markdown_text):
        self.output_browser.setMarkdown(markdown_text)
        self.adjust_height_to_content()

    def adjust_height_to_content(self):
        base_h = 60
        out_h = 0
        if self.output_container.isVisible():
            doc_h = self.output_browser.document().size().height()
            out_h = min(doc_h + 30, 600) 
            if out_h < 100: out_h = 100
            
        target_h = base_h + out_h
        self.resize(self.width(), int(target_h))

    # --- Window Dragging ---
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def clear_history(self):
        self.conversation_history = []
        self.output_browser.clear()
        self.output_container.setVisible(False)
        self.action_history.clear_history()
        self.adjust_height_to_content()
        self.show_toast("Memory cleared.")

    def closeEvent(self, event):
        """Handle close event - minimize to tray instead of closing."""
        event.ignore()
        self.minimize_to_tray()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = SentinelOverlay()
    window.show()
    sys.exit(app.exec())
