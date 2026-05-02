import sys
from unittest.mock import MagicMock

# Mock required dependencies to bypass missing environment packages
sys.modules['PyQt6'] = MagicMock()
sys.modules['PyQt6.QtWidgets'] = MagicMock()
sys.modules['PyQt6.QtCore'] = MagicMock()
sys.modules['PyQt6.QtGui'] = MagicMock()
sys.modules['psutil'] = MagicMock()
sys.modules['pygetwindow'] = MagicMock()
sys.modules['pyautogui'] = MagicMock()
sys.modules['mss'] = MagicMock()
sys.modules['Pillow'] = MagicMock()
sys.modules['PIL'] = MagicMock()
sys.modules['requests'] = MagicMock()
from executor_agent import SecurityValidator, Toolkit
import os

print("--- Admin Security Verification ---")

validator = SecurityValidator()
toolkit = Toolkit(validator)

print(f"Is Admin: {toolkit.is_admin()}")

# Test 1: Allowed Command (Wildcard)
action_safe = {"type": "command", "params": {"command": "ipconfig /all"}}
print(f"Checking 'ipconfig': {validator.validate(action_safe)} (Expected: True/Safe)")

# Test 2: Denied Keyword
action_unsafe = {"type": "command", "params": {"command": "format c: /q"}}
print(f"Checking 'format c:': {validator.validate(action_unsafe)} (Expected: False/Block)")

# Test 3: Protected Path Write
action_protected = {"type": "file_write", "params": {"filepath": "C:\\Windows\\System32\\test.dll", "content": "hack"}}
print(f"Checking write to C:\\Windows: {validator.validate(action_protected)} (Expected: False/Block)")

# Test 4: Sandbox Write (Allowed)
action_sandbox = {"type": "file_write", "params": {"filepath": "C:\\SentinelSandbox\\test.txt", "content": "hello"}}
print(f"Checking write to Sandbox: {validator.validate(action_sandbox)} (Expected: True/Allowed - depending on policy config)")

# Test 5: High Risk Warning (should be allowed but logged)
action_risky = {"type": "command", "params": {"command": "net user admin password"}}
# Note: SecurityValidator returns True for high risk (it just logs a warning) unless blocked by something else
print(f"Checking 'net user' (High Risk): {validator.validate(action_risky)} (Expected: True)")

print("--- Verification Complete ---")

import subprocess
from unittest.mock import MagicMock
# Mock subprocess.Popen for tests to avoid powershell dependency
original_popen = subprocess.Popen
def mock_popen(*args, **kwargs):
    if args and args[0] and isinstance(args[0], list) and args[0][0] == "powershell":
        mock = MagicMock()
        mock.poll.return_value = None
        mock.stdout.readline.return_value = ""
        return mock
    return original_popen(*args, **kwargs)
subprocess.Popen = mock_popen
