
import sys
import subprocess
from unittest.mock import MagicMock
# Mock subprocess for testing since we are not on windows
original_popen = subprocess.Popen
def mock_popen(*args, **kwargs):
    if args and args[0] and isinstance(args[0], list) and args[0][0] == "powershell":
        mock = MagicMock()
        mock.poll.return_value = None
        mock.stdout.readline.return_value = "END_OF_CMD_\n"
        return mock
    return original_popen(*args, **kwargs)
subprocess.Popen = mock_popen
sys.modules['psutil'] = MagicMock()

import os
import sys
import time
from executor_agent import Toolkit, SecurityValidator
import logging

# Configure basic logging to see audit events if possible, or just print
logging.basicConfig(level=logging.INFO)

def test_persistence():
    print("Initializing Toolkit...")
    validator = SecurityValidator()
    toolkit = Toolkit(validator)
    
    print("\n--- Test 1: Shell Liveness ---")
    res = toolkit.shell.execute("Write-Host 'Shell is alive'")
    print(f"Liveness Check: {res.strip()}")
    
    print("\n--- Test 2: Directory Persistence ---")
    # 1. Get initial location with explicit Write-Host
    res1 = toolkit.shell.execute("Write-Host (Get-Location).Path")
    print(f"Initial Path: {res1.strip()}")
    
    # 2. Change Directory
    print("Executing 'cd ..' ...")
    # Using Set-Location is safer alias in PS, but cd works too
    toolkit.shell.execute("Set-Location ..")
    
    # 3. Check new location
    res2 = toolkit.shell.execute("Write-Host (Get-Location).Path")
    print(f"New Path: {res2.strip()}")
    
    if res1.strip() and res2.strip() and res1.strip() != res2.strip():
        print("✅ Directory changed successfully.")
    else:
        print(f"❌ Directory change failed. Old: '{res1.strip()}', New: '{res2.strip()}'")

    print("\n--- Test 3: Variable Persistence ---")
    toolkit.shell.execute("$x = 'SentinelAlive'")
    res3 = toolkit.shell.execute("Write-Host $x")
    print(f"Variable Content: {res3.strip()}")
    
    if "SentinelAlive" in res3:
        print("✅ Variable persistence CONFIRMED.")
    else:
        print("❌ Variable persistence FAILED.")

    toolkit.shell.close()

if __name__ == "__main__":
    test_persistence()
