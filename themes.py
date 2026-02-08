"""
Theme System for Project Sentinel GUI
Provides dark, light, and neo (modern minimal) theme stylesheets.
"""

# Neo Theme (Modern Minimal - Inspired by Neo AI Chat)
NEO_THEME = {
    "name": "neo",
    "stylesheet": """
        QWidget {
            font-family: 'Segoe UI', 'Inter', sans-serif;
        }
        QWidget#container {
            background-color: #FFFFFF;
            border-radius: 20px;
            border: 1px solid rgba(0, 0, 0, 0.06);
        }
        QTextBrowser {
            background-color: transparent;
            border: none;
            color: #374151;
            font-size: 14px;
            padding: 10px;
            line-height: 1.6;
        }
        QLineEdit {
            background-color: #FFFFFF;
            color: #374151;
            font-size: 15px;
            border: 1px solid #E5E7EB;
            border-radius: 24px;
            padding: 12px 20px;
            selection-background-color: #4A9EFF;
        }
        QLineEdit:focus {
            border: 1px solid #4A9EFF;
        }
        QLineEdit::placeholder {
            color: #9CA3AF;
        }
        QPushButton {
            background-color: #F3F4F6;
            color: #374151;
            border: none;
            padding: 8px 16px;
            border-radius: 12px;
            font-weight: 500;
        }
        QPushButton:hover {
            background-color: #E5E7EB;
        }
        QPushButton:pressed {
            background-color: #D1D5DB;
        }
        QPushButton#primary {
            background-color: #1F2937;
            color: #FFFFFF;
            border-radius: 20px;
            padding: 10px 16px;
        }
        QPushButton#primary:hover {
            background-color: #374151;
        }
        QScrollBar:vertical {
            border: none;
            background: transparent;
            width: 6px;
            margin: 0px;
        }
        QScrollBar::handle:vertical {
            background: #D1D5DB;
            min-height: 20px;
            border-radius: 3px;
        }
        QScrollBar::handle:vertical:hover {
            background: #9CA3AF;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }
        QListWidget {
            background-color: #FFFFFF;
            border: 1px solid #E5E7EB;
            border-radius: 12px;
            color: #374151;
        }
        QListWidget::item {
            padding: 8px 12px;
            border-bottom: 1px solid #F3F4F6;
        }
        QListWidget::item:selected {
            background-color: #EFF6FF;
            color: #1E40AF;
        }
        QListWidget::item:hover {
            background-color: #F9FAFB;
        }
        QMenu {
            background-color: #FFFFFF;
            border: 1px solid #E5E7EB;
            border-radius: 12px;
            padding: 8px;
        }
        QMenu::item {
            padding: 10px 20px;
            color: #374151;
            border-radius: 8px;
        }
        QMenu::item:selected {
            background-color: #F3F4F6;
        }
        QTabWidget::pane {
            border: 1px solid #E5E7EB;
            background: #FFFFFF;
            border-radius: 12px;
        }
        QTabBar::tab {
            background: #F9FAFB;
            color: #6B7280;
            padding: 10px 20px;
            border-top-left-radius: 8px;
            border-top-right-radius: 8px;
            margin-right: 2px;
        }
        QTabBar::tab:selected {
            background: #FFFFFF;
            color: #1F2937;
            font-weight: 500;
        }
        QProgressBar {
            border: none;
            background: #E5E7EB;
            border-radius: 2px;
        }
        QProgressBar::chunk {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #F97316, stop:0.5 #FB923C, stop:1 #FBBF24);
            border-radius: 2px;
        }
    """,
    "colors": {
        "background": "#F5F7FA",
        "card": "#FFFFFF",
        "foreground": "#374151",
        "foreground_secondary": "#6B7280",
        "accent": "#4A9EFF",
        "accent_secondary": "#F97316",
        "warning": "#EF4444",
        "success": "#10B981",
        "border": "#E5E7EB",
        "input_bg": "#FFFFFF",
        "orb_start": "#FDBA74",
        "orb_end": "#F97316",
    }
}

# Dark Theme
DARK_THEME = {
    "name": "dark",
    "stylesheet": """
        QWidget {
            font-family: 'Segoe UI', sans-serif;
        }
        QWidget#container {
            background-color: #1e1e1e;
            border-radius: 16px;
            border: 1px solid #333;
        }
        QTextBrowser {
            background-color: transparent;
            border: none;
            color: #e0e0e0;
            font-size: 14px;
            padding: 5px;
        }
        QLineEdit {
            background-color: #2b2b2b;
            color: #ffffff;
            font-size: 15px;
            border: 1px solid #3d3d3d;
            border-radius: 24px;
            padding: 12px 20px;
            selection-background-color: #47C9FF;
        }
        QLineEdit:focus {
            border: 1px solid #47C9FF;
        }
        QPushButton {
            background-color: #333333;
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 12px;
            font-weight: 500;
        }
        QPushButton:hover {
            background-color: #444444;
        }
        QPushButton:pressed {
            background-color: #222222;
        }
        QPushButton#primary {
            background-color: #47C9FF;
            color: #1e1e1e;
            border-radius: 20px;
        }
        QPushButton#primary:hover {
            background-color: #6DD5FF;
        }
        QScrollBar:vertical {
            border: none;
            background: #1a1a1a;
            width: 6px;
            margin: 0px;
        }
        QScrollBar::handle:vertical {
            background: #444;
            min-height: 20px;
            border-radius: 3px;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }
        QListWidget {
            background-color: #252525;
            border: 1px solid #333;
            border-radius: 8px;
            color: #e0e0e0;
        }
        QListWidget::item {
            padding: 5px;
            border-bottom: 1px solid #333;
        }
        QListWidget::item:selected {
            background-color: #47C9FF33;
        }
        QListWidget::item:hover {
            background-color: #333;
        }
        QMenu {
            background-color: #252525;
            border: 1px solid #444;
            border-radius: 8px;
            padding: 5px;
        }
        QMenu::item {
            padding: 8px 20px;
            color: #e0e0e0;
        }
        QMenu::item:selected {
            background-color: #47C9FF33;
        }
        QTabWidget::pane {
            border: 1px solid #333;
            background: #1e1e1e;
        }
        QTabBar::tab {
            background: #252525;
            color: #aaa;
            padding: 8px 16px;
            border-top-left-radius: 4px;
            border-top-right-radius: 4px;
        }
        QTabBar::tab:selected {
            background: #333;
            color: #fff;
        }
    """,
    "colors": {
        "background": "#1e1e1e",
        "card": "#252525",
        "foreground": "#e0e0e0",
        "foreground_secondary": "#888888",
        "accent": "#47C9FF",
        "accent_secondary": "#A46DD6",
        "warning": "#FF6464",
        "success": "#aaffaa",
        "border": "#333",
        "input_bg": "#2b2b2b",
        "orb_start": "#47C9FF",
        "orb_end": "#A46DD6",
    }
}

# Light Theme
LIGHT_THEME = {
    "name": "light",
    "stylesheet": """
        QWidget {
            font-family: 'Segoe UI', sans-serif;
        }
        QWidget#container {
            background-color: #ffffff;
            border-radius: 16px;
            border: 1px solid #d0d0d0;
        }
        QTextBrowser {
            background-color: transparent;
            border: none;
            color: #333333;
            font-size: 14px;
            padding: 5px;
        }
        QLineEdit {
            background-color: #f5f5f5;
            color: #333333;
            font-size: 15px;
            border: 1px solid #cccccc;
            border-radius: 24px;
            padding: 12px 20px;
            selection-background-color: #0078D4;
        }
        QLineEdit:focus {
            border: 1px solid #0078D4;
        }
        QPushButton {
            background-color: #e8e8e8;
            color: #333333;
            border: 1px solid #cccccc;
            padding: 8px 16px;
            border-radius: 12px;
            font-weight: 500;
        }
        QPushButton:hover {
            background-color: #d0d0d0;
        }
        QPushButton:pressed {
            background-color: #c0c0c0;
        }
        QScrollBar:vertical {
            border: none;
            background: #f0f0f0;
            width: 6px;
            margin: 0px;
        }
        QScrollBar::handle:vertical {
            background: #c0c0c0;
            min-height: 20px;
            border-radius: 3px;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }
        QListWidget {
            background-color: #fafafa;
            border: 1px solid #d0d0d0;
            border-radius: 8px;
            color: #333333;
        }
        QListWidget::item {
            padding: 5px;
            border-bottom: 1px solid #e0e0e0;
        }
        QListWidget::item:selected {
            background-color: #0078D433;
        }
        QListWidget::item:hover {
            background-color: #f0f0f0;
        }
        QMenu {
            background-color: #ffffff;
            border: 1px solid #d0d0d0;
            border-radius: 8px;
            padding: 5px;
        }
        QMenu::item {
            padding: 8px 20px;
            color: #333333;
        }
        QMenu::item:selected {
            background-color: #0078D433;
        }
        QTabWidget::pane {
            border: 1px solid #d0d0d0;
            background: #ffffff;
        }
        QTabBar::tab {
            background: #f0f0f0;
            color: #666;
            padding: 8px 16px;
            border-top-left-radius: 4px;
            border-top-right-radius: 4px;
        }
        QTabBar::tab:selected {
            background: #e0e0e0;
            color: #333;
        }
    """,
    "colors": {
        "background": "#ffffff",
        "card": "#ffffff",
        "foreground": "#333333",
        "foreground_secondary": "#666666",
        "accent": "#0078D4",
        "accent_secondary": "#7B68EE",
        "warning": "#D32F2F",
        "success": "#2E7D32",
        "border": "#d0d0d0",
        "input_bg": "#f5f5f5",
        "orb_start": "#0078D4",
        "orb_end": "#7B68EE",
    }
}

# Available themes
THEMES = {
    "neo": NEO_THEME,
    "dark": DARK_THEME,
    "light": LIGHT_THEME
}

# Default theme
DEFAULT_THEME = "neo"


def get_theme(name: str) -> dict:
    """Get a theme by name, defaults to neo."""
    return THEMES.get(name, NEO_THEME)


def get_theme_names() -> list:
    """Get list of available theme names."""
    return list(THEMES.keys())
