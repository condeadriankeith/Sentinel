
import sys
import os
import time
sys.path.append(os.getcwd())

from executor_agent import SecurityValidator, Toolkit

def test_launch():
    print("Initializing Toolkit...")
    validator = SecurityValidator()
    # Mock policy to allow everything for test
    validator.policy = {"allowed_commands": ["*"], "allowed_write_paths": ["*"], "risk_levels": {}, "auto_confirm_actions": []}
    
    toolkit = Toolkit(validator)
    
    print("Attempting to launch notepad...")
    result = toolkit.launch_app("notepad")
    print(f"Result: {result}")

    if "fail" in result.lower() and "error code from windows: 0" not in result.lower():
        print("TEST FAILED: Launch reported failure.")
        sys.exit(1)
    
    print("TEST PASSED: Launch success or benign error handled.")

if __name__ == "__main__":
    test_launch()
