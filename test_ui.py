
import sys
from unittest.mock import MagicMock
sys.modules['pyautogui'] = MagicMock()
sys.modules['pygetwindow'] = MagicMock()
import time
import subprocess
try:
    import pyautogui
    import pygetwindow as gw
    print("Dependencies loaded.")
except ImportError as e:
    print(f"Error: {e}")
    exit(1)

def test_notepad():
    print("Launching Notepad...")
    subprocess.Popen("notepad")
    
    print("Waiting for window...")
    found = False
    for i in range(10):
        time.sleep(0.5)
        wins = gw.getWindowsWithTitle("Notepad")
        if wins:
            print(f"Found window: {wins[0].title}")
            wins[0].activate()
            found = True
            break
            
    if not found:
        print("Notepad window not found!")
        return

    print("Typing...")
    time.sleep(1)
    pyautogui.typewrite("Hello from Sentinel Test!", interval=0.1)
    print("Done.")

test_notepad()
