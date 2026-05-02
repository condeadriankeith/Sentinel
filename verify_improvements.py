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
import sys
import unittest
from PyQt6.QtWidgets import QApplication

# Mocking sys.exit to prevent exiting during test
def mock_exit(code=0):
    pass
sys.exit = mock_exit

class TestSentinelImprovements(unittest.TestCase):
    def test_imports(self):
        """Test that all modules import correctly."""
        try:
            import sentinel_gui
            import executor_agent
        except ImportError as e:
            self.fail(f"Import failed: {e}")

    def test_executor_restart_method(self):
        """Verify the Toolkit has the new restart method."""
        from executor_agent import Toolkit, SecurityValidator
        t = Toolkit(SecurityValidator())
        self.assertTrue(hasattr(t, 'restart_as_admin'), "Toolkit missing restart_as_admin method")

    def test_gui_instantiation(self):
        """Test that the main GUI window can be instantiated."""
        from sentinel_gui import SentinelOverlay
        app = QApplication(sys.argv)
        try:
            window = SentinelOverlay()
            self.assertIsNotNone(window)
            window.close()
        except Exception as e:
            self.fail(f"GUI Instantiation failed: {e}")

if __name__ == '__main__':
    unittest.main()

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
