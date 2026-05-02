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
import unittest
import os
import shutil
from executor_agent import SecurityValidator

class TestGatekeeper(unittest.TestCase):
    def setUp(self):
        self.validator = SecurityValidator("security_policy.json")
        # Ensure sandbox exists for testing
        os.makedirs("Sentinel_Sandbox", exist_ok=True)

    def tearDown(self):
        # Clean up sandbox
        if os.path.exists("Sentinel_Sandbox/test_file.txt"):
            os.remove("Sentinel_Sandbox/test_file.txt")

    def test_denied_keyword(self):
        action = {"type": "command", "params": {"command": "echo rm -rf /"}}
        result = self.validator.validate(action)
        self.assertFalse(result["allowed"], "Should block denied keyword 'rm -rf'")
        self.assertEqual(result["risk"], "CRITICAL")

    def test_path_traversal(self):
        action = {"type": "file_write", "params": {"filepath": "Sentinel_Sandbox/../bad_file.txt", "content": "test"}}
        result = self.validator.validate(action)
        self.assertFalse(result["allowed"], "Should block path traversal")
        self.assertEqual(result["risk"], "CRITICAL")

    def test_write_outside_sandbox(self):
        action = {"type": "file_write", "params": {"filepath": "C:/Windows/System32/hack.txt", "content": "test"}}
        result = self.validator.validate(action)
        self.assertFalse(result["allowed"], "Should block write outside sandbox")

    def test_write_inside_sandbox(self):
        action = {"type": "file_write", "params": {"filepath": "Sentinel_Sandbox/safe.txt", "content": "safe"}}
        result = self.validator.validate(action)
        self.assertTrue(result["allowed"], "Should allow write inside sandbox")
        self.assertEqual(result["risk"], "SAFE")

    def test_allowed_command(self):
        action = {"type": "command", "params": {"command": "dir Sentinel_Sandbox"}}
        result = self.validator.validate(action)
        self.assertTrue(result["allowed"], "Should allow 'dir'")
        self.assertEqual(result["risk"], "MODERATE")

    def test_unknown_command_block(self):
        action = {"type": "command", "params": {"command": "random_executable"}}
        result = self.validator.validate(action)
        # Assuming random_executable is not in allowlist or high risk
        self.assertFalse(result["allowed"], "Should block unknown commands")

    def test_high_risk_command_flag(self):
        action = {"type": "command", "params": {"command": "net user"}}
        result = self.validator.validate(action)
        # High risk commands are technically allowed but flagged CRITICAL
        self.assertTrue(result["allowed"], "Should technically allow high risk command (to prompt user)")
        self.assertEqual(result["risk"], "CRITICAL")
        
        confirmation = self.validator.requires_confirmation(action, result)
        self.assertTrue(confirmation, "High risk command MUST require confirmation")

if __name__ == "__main__":
    unittest.main()
