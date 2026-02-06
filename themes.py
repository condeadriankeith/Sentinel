"""
Theme System for Project Sentinel GUI
Provides dark and light theme stylesheets.
"""

# Dark Theme (Default)
DARK_THEME = {
    "name": "dark",
    "stylesheet": """
        QWidget {
            font-family: 'Segoe UI', sans-serif;
        }
        QWidget#container {
            background-color: #1e1e1e;
            border-radius: 8px;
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
            border-radius: 6px;
            padding: 8px;
            selection-background-color: #47C9FF;
        }
        QLineEdit:focus {
            border: 1px solid #47C9FF;
        }
        QPushButton {
            background-color: #333333;
            color: white;
            border: none;
            padding: 6px 12px;
            border-radius: 4px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #444444;
        }
        QPushButton:pressed {
            background-color: #222222;
        }
        QScrollBar:vertical {
            border: none;
            background: #1a1a1a;
            width: 8px;
            margin: 0px;
        }
        QScrollBar::handle:vertical {
            background: #444;
            min-height: 20px;
            border-radius: 4px;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }
        QListWidget {
            background-color: #252525;
            border: 1px solid #333;
            border-radius: 4px;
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
            border-radius: 4px;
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
        "foreground": "#e0e0e0",
        "accent": "#47C9FF",
        "accent_secondary": "#A46DD6",
        "warning": "#FF6464",
        "success": "#aaffaa",
        "border": "#333",
        "input_bg": "#2b2b2b",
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
            border-radius: 8px;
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
            border-radius: 6px;
            padding: 8px;
            selection-background-color: #0078D4;
        }
        QLineEdit:focus {
            border: 1px solid #0078D4;
        }
        QPushButton {
            background-color: #e8e8e8;
            color: #333333;
            border: 1px solid #cccccc;
            padding: 6px 12px;
            border-radius: 4px;
            font-weight: bold;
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
            width: 8px;
            margin: 0px;
        }
        QScrollBar::handle:vertical {
            background: #c0c0c0;
            min-height: 20px;
            border-radius: 4px;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }
        QListWidget {
            background-color: #fafafa;
            border: 1px solid #d0d0d0;
            border-radius: 4px;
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
            border-radius: 4px;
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
        "foreground": "#333333",
        "accent": "#0078D4",
        "accent_secondary": "#7B68EE",
        "warning": "#D32F2F",
        "success": "#2E7D32",
        "border": "#d0d0d0",
        "input_bg": "#f5f5f5",
    }
}

# Available themes
THEMES = {
    "dark": DARK_THEME,
    "light": LIGHT_THEME
}


def get_theme(name: str) -> dict:
    """Get a theme by name, defaults to dark."""
    return THEMES.get(name, DARK_THEME)


def get_theme_names() -> list:
    """Get list of available theme names."""
    return list(THEMES.keys())
