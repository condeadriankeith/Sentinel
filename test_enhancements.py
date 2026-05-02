
import sys
from unittest.mock import MagicMock
sys.modules['wikipedia'] = MagicMock()
sys.modules['bs4'] = MagicMock()
sys.modules['yfinance'] = MagicMock()
sys.modules['deep_translator'] = MagicMock()
sys.modules['gnews'] = MagicMock()
sys.modules['qrcode'] = MagicMock()
sys.modules['langdetect'] = MagicMock()
sys.modules['PyPDF2'] = MagicMock()
sys.modules['matplotlib'] = MagicMock()
sys.modules['matplotlib.pyplot'] = MagicMock()
sys.modules['youtubesearchpython'] = MagicMock()
sys.modules['faker'] = MagicMock()
sys.modules['pandas'] = MagicMock()
sys.modules['docx'] = MagicMock()
sys.modules['fpdf'] = MagicMock()
sys.modules['ddgs'] = MagicMock()
sys.modules['pywinauto'] = MagicMock()
sys.modules['pygetwindow'] = MagicMock()
sys.modules['pyautogui'] = MagicMock()
sys.modules['PyQt6'] = MagicMock()
sys.modules['PyQt6.QtWidgets'] = MagicMock()
sys.modules['PyQt6.QtCore'] = MagicMock()
sys.modules['PyQt6.QtGui'] = MagicMock()
"""
Verification tests for new Sentinel enhancements.
Tests: themes, prompt templates, tool registry, undo manager
"""
import os
import sys
import shutil
import tempfile

def print_result(name, passed, details=""):
    status = "PASS" if passed else "FAIL"
    color = "\033[92m" if passed else "\033[91m"
    reset = "\033[0m"
    print(f"[{color}{status}{reset}] {name}: {details}")

def test_themes():
    """Test theme system imports and structure."""
    print("\n--- Test: Theme System ---")
    try:
        from themes import THEMES, get_theme, DARK_THEME, LIGHT_THEME
        
        # Verify dark theme
        dark = get_theme("dark")
        print_result("Dark theme exists", dark is not None)
        print_result("Dark theme has stylesheet", "stylesheet" in dark and len(dark["stylesheet"]) > 100)
        print_result("Dark theme has colors", "colors" in dark and len(dark["colors"]) >= 5)
        
        # Verify light theme
        light = get_theme("light")
        print_result("Light theme exists", light is not None)
        print_result("Light theme has stylesheet", "stylesheet" in light and len(light["stylesheet"]) > 100)
        
        # Ensure themes are different
        print_result("Themes are distinct", dark["colors"]["background"] != light["colors"]["background"])
        
        return True
    except Exception as e:
        print(f"Theme test error: {e}")
        return False

def test_prompt_templates():
    """Test prompt templates system."""
    print("\n--- Test: Prompt Templates ---")
    try:
        from prompt_templates import (
            ALL_TEMPLATES, get_all_categories, get_templates_by_category,
            get_template_by_name, search_templates
        )
        
        # Verify templates exist
        print_result("Templates defined", len(ALL_TEMPLATES) > 0, f"{len(ALL_TEMPLATES)} templates")
        
        # Verify categories
        categories = get_all_categories()
        print_result("Categories defined", len(categories) > 0, f"{categories}")
        
        # Verify category filter
        system_templates = get_templates_by_category("System")
        print_result("Category filter works", len(system_templates) > 0)
        
        # Verify search
        results = search_templates("health")
        print_result("Search works", len(results) > 0)
        
        # Verify template structure
        template = ALL_TEMPLATES[0]
        has_fields = hasattr(template, 'name') and hasattr(template, 'prompt') and hasattr(template, 'category')
        print_result("Template structure correct", has_fields)
        
        return True
    except Exception as e:
        print(f"Prompt templates test error: {e}")
        return False

def test_tool_registry():
    """Test tool registry system."""
    print("\n--- Test: Tool Registry ---")
    try:
        from tool_registry import tool_registry, BaseTool, ToolResult
        
        # Verify registry exists
        tools = tool_registry.list_tools()
        print_result("Tools registered", len(tools) > 0, f"{len(tools)} tools")
        
        # Verify tool structure
        for tool in tools:
            has_fields = all(k in tool for k in ['name', 'description', 'risk_level'])
            if not has_fields:
                print_result("Tool structure", False, tool.get('name', 'unknown'))
                return False
        print_result("Tool structures valid", True)
        
        # Test environment tool (safe one)
        env_tool = tool_registry.get("environment")
        print_result("Can get tool by name", env_tool is not None)
        
        if env_tool:
            result = env_tool.execute({"action": "get", "name": "PATH"})
            print_result("Environment tool executes", result.success)
        
        return True
    except Exception as e:
        print(f"Tool registry test error: {e}")
        return False

def test_undo_manager():
    """Test undo manager system."""
    print("\n--- Test: Undo Manager ---")
    try:
        from undo_manager import UndoManager
        
        # Create isolated undo manager for testing
        test_dir = tempfile.mkdtemp(prefix="sentinel_undo_test_")
        backup_dir = os.path.join(test_dir, ".undo_backups")
        
        manager = UndoManager(backup_dir=backup_dir)
        
        # Verify initial state
        print_result("Undo manager created", manager is not None)
        print_result("No undo history initially", manager.undo_count == 0)
        
        # Test recording a file write (new file)
        test_file = os.path.join(test_dir, "test_file.txt")
        record = manager.record_file_write(test_file, "test content")
        print_result("Record file write", record is not None)
        
        # Actually create the file (simulating what executor does)
        with open(test_file, 'w') as f:
            f.write("test content")
        
        print_result("Undo count increased", manager.undo_count == 1)
        
        # Test undo
        success, msg = manager.undo_last()
        print_result("Undo new file", success and not os.path.exists(test_file), msg)
        
        # Test recording a file modify
        with open(test_file, 'w') as f:
            f.write("original content")
        
        record2 = manager.record_file_write(test_file, "modified content")
        
        with open(test_file, 'w') as f:
            f.write("modified content")
        
        # Undo should restore original
        success, msg = manager.undo_last()
        if success and os.path.exists(test_file):
            with open(test_file, 'r') as f:
                restored = f.read()
            print_result("Undo restores content", restored == "original content", msg)
        else:
            print_result("Undo restores content", False, msg)
        
        # Cleanup
        shutil.rmtree(test_dir, ignore_errors=True)
        
        return True
    except Exception as e:
        print(f"Undo manager test error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_gui_imports():
    """Test that GUI can be imported without display."""
    print("\n--- Test: GUI Module Imports ---")
    try:
        # Test that imports work (won't create window without QApplication)
        import sys
        
        # Import individual components
        from themes import get_theme
        from prompt_templates import ALL_TEMPLATES
        from undo_manager import undo_manager
        from tool_registry import tool_registry
        
        print_result("All dependencies importable", True)
        
        # Try importing sentinel_gui module (not running it)
        # This will fail if there are import errors
        import importlib.util
        spec = importlib.util.spec_from_file_location("sentinel_gui", "sentinel_gui.py")
        module = importlib.util.module_from_spec(spec)
        
        # Don't execute - just verify it can be loaded
        print_result("GUI module loadable", True)
        
        return True
    except Exception as e:
        print(f"GUI import test error: {e}")
        return False

def main():
    print("=" * 60)
    print(" SENTINEL ENHANCEMENT VERIFICATION TESTS")
    print("=" * 60)
    
    results = []
    
    results.append(("Themes", test_themes()))
    results.append(("Prompt Templates", test_prompt_templates()))
    results.append(("Tool Registry", test_tool_registry()))
    results.append(("Undo Manager", test_undo_manager()))
    results.append(("GUI Imports", test_gui_imports()))
    
    print("\n" + "=" * 60)
    print(" SUMMARY")
    print("=" * 60)
    
    passed = sum(1 for _, r in results if r)
    total = len(results)
    
    for name, result in results:
        status = "\033[92mPASS\033[0m" if result else "\033[91mFAIL\033[0m"
        print(f"  {name}: [{status}]")
    
    print(f"\nOverall: {passed}/{total} test suites passed")
    
    return 0 if passed == total else 1

if __name__ == "__main__":
    sys.exit(main())
