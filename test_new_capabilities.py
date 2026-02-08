
import os
import sys
import time
from executor_agent import Toolkit, SecurityValidator
from tool_registry import tool_registry

def test_windows_automation():
    print("--- Testing Windows Automation Tool ---")
    validator = SecurityValidator()
    # Mock policy to allow everything for test
    validator.policy = {"allowed_commands": ["*"], "allowed_write_paths": ["*"], "risk_levels": {}, "auto_confirm_actions": []}
    toolkit = Toolkit(validator)
    
    # 1. List Windows
    print("\n[1] Listing Windows:")
    result = tool_registry.execute("windows_automation", {"action": "list_elements"})
    print(f"Success: {result.success}")
    if result.success:
        print(f"Output: {result.output[:200]}...")

    # 2. Find element in a common window (e.g. Taskbar or a newly launched Notepad)
    print("\n[2] Launching Notepad and waiting for 'File' menu:")
    toolkit.launch_app("notepad")
    
    # Use the new wait_for_element action
    result = tool_registry.execute("windows_automation", {
        "action": "wait_for_element", 
        "window_title": ".*Notepad.*", 
        "element_name": "File",
        "timeout": 5
    })
    print(f"Success: {result.success}")
    if result.success:
        print(f"Output: {result.output}")
    else:
        print(f"Error: {result.error}")

    # 3. Test Command with Admin (simulated)
    print("\n[3] Testing Command as Admin (Trigger Only):")
    # This won't actually capture output but should return the trigger message
    res = toolkit.execute_action({
        "type": "command",
        "params": {"command": "whoami", "run_as_admin": True}
    })
    print(f"Result: {res}")

    # Clean up
    toolkit.close_app("notepad")

if __name__ == "__main__":
    # Ensure requirements are met for test
    try:
        import pywinauto
        import pyautogui
        test_windows_automation()
    except ImportError as e:
        print(f"Skipping test: Missing dependency {e}")
        print("Please install: pip install pywinauto pyautogui")
