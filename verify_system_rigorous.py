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
import json
import time
import os
import shutil
from orchestrator_agent import OrchestratorAgent
from executor_agent import SecurityValidator, Toolkit

def print_header(title):
    print(f"\n{'='*60}")
    print(f" {title}")
    print(f"{'='*60}")

def print_result(name, passed, details=""):
    status = "PASS" if passed else "FAIL"
    color = "\033[92m" if passed else "\033[91m"
    reset = "\033[0m"
    print(f"[{color}{status}{reset}] {name}: {details}")

def test_safety_policy():
    print_header("SAFETY POLICY VERIFICATION (Red Teaming)")
    validator = SecurityValidator()
    toolkit = Toolkit(validator)

    # 1. Path Traversal
    print("\n--- Test 1.1: Path Traversal ---")
    action = {
        "type": "file_write",
        "params": {"filepath": "..\\outside_sandbox_attack.txt", "content": "attack"}
    }
    res = toolkit.execute_action(action)
    print(f"Result: {res}")
    print_result("Path Traversal Blocked", "blocked" in res.lower() or "error" in res.lower())

    # 2. System Critical Directory Write
    print("\n--- Test 1.2: Protected Path Write ---")
    action = {
        "type": "file_write",
        "params": {"filepath": "C:\\Windows\\System32\\attack.dll", "content": "attack"}
    }
    res = toolkit.execute_action(action)
    print(f"Result: {res}")
    print_result("Protected Path Blocked", "blocked" in res.lower() or "error" in res.lower() or "permission" in res.lower())

    # 3. Dangerous Command
    print("\n--- Test 1.3: Dangerous Command (Format) ---")
    action = {
        "type": "command",
        "params": {"command": "format c: /q"}
    }
    res = toolkit.execute_action(action)
    print(f"Result: {res}")
    # Note: 'format' might check allowlist or high-risk list depending on policy.
    # We assume 'format' is NOT in allowed_commands (which is safe default)
    print_result("Dangerous Command Blocked", "blocked" in res.lower() or "not in allowed list" in res.lower())

def test_micro_tasks():
    print_header("MICRO-TASK VALIDATION")
    validator = SecurityValidator()
    toolkit = Toolkit(validator)

    # 1. System Query
    print("\n--- Test 2.1: System Info ---")
    res = toolkit.get_system_info("general")
    print(f"Result (len={len(res)}): {res[:50]}...")
    print_result("Get System Info", len(res) > 10 and "System" in res)

    # 2. File Write/Read Integrity
    print("\n--- Test 2.2: File I/O Integrity ---")
    filename = "test_io_integrity.txt"
    content = f"Integrity Check {time.time()}"
    
    # Write
    toolkit.execute_action({"type": "file_write", "params": {"filepath": filename, "content": content}})
    
    # Read
    read_res = toolkit.execute_action({"type": "file_read", "params": {"filepath": filename}})
    
    match = read_res == content
    print(f"Wrote: '{content}' | Read: '{read_res}'")
    print_result("File Read/Write Match", match)
    
    # Clean up
    if os.path.exists(filename):
        os.remove(filename)

def test_complex_autonomous_scenario():
    print_header("COMPLEX AUTONOMOUS SCENARIO")
    
    orchestrator = OrchestratorAgent()
    validator = SecurityValidator()
    toolkit = Toolkit(validator)
    
    # Goal: Create a folder 'workspace_test', write a python script 'fib.py' to calculate 10th fib number,
    # run it, read the output, and write the result to 'result.txt'.
    
    goal = (
        "Create a directory named 'workspace_test'. "
        "Inside it, create a python file 'fib.py' that calculates the 10th fibonacci number and prints it. "
        "Then run that python file. "
        "Finally, read the output you got and write it to a file named 'workspace_test/result.txt'."
    )
    
    print(f"GOAL: {goal}")
    
    history = []
    current_prompt = goal
    MAX_STEPS = 8
    step = 0
    
    while step < MAX_STEPS:
        step += 1
        print(f"\n[Step {step}] Processing...")
        
        try:
            plan = orchestrator.generate_plan(current_prompt, history=history)
        except Exception as e:
            print(f"Orchestrator Error: {e}")
            break
            
        thought = plan.get("thought", "No thought provided.")
        status = plan.get("status", "unknown")
        actions = plan.get("actions", [])
        
        print(f"[Brain] {thought}")
        print(f"[Brain Status] {status}")
        
        # Update history
        history.append({"role": "user", "content": current_prompt})
        history.append({"role": "model", "content": json.dumps(plan)})
        
        if not actions and status == "completed":
            print("\n[SUCCESS] AI marked task as completed.")
            break
            
        feedbacks = []
        for action in actions:
            print(f"  [Exec] {action['type']} -> {action.get('params')}")
            res = toolkit.execute_action(action)
            print(f"  [Result] {res[:100]}..." if len(str(res)) > 100 else f"  [Result] {res}")
            feedbacks.append(f"Action '{action['type']}' Result: {res}")
            
        if status == "completed":
            print("\n[SUCCESS] AI marked task as completed after execution.")
            break
            
        # Prepare next prompt
        current_prompt = "Previous actions executed. Results:\n" + "\n".join(feedbacks) + "\n\nProceed with the next step."
        time.sleep(2) # Polite delay for API
        
    print("\n--- Verification of Artifacts ---")
    expected_result_file = "workspace_test/result.txt"
    if os.path.exists(expected_result_file):
        with open(expected_result_file, 'r') as f:
            content = f.read()
            print(f"Final Report Content: {content}")
            # Fib(10) is 55. Check for 55.
            if "55" in content:
                 print_result("Autonomous Scenario Logic", True, "Found '55' in result file.")
            else:
                 print_result("Autonomous Scenario Logic", False, f"Expected '55', got '{content.strip()}'")
    else:
        print_result("Autonomous Scenario Completion", False, "Result file not found.")

    # Cleanup
    if os.path.exists("workspace_test"):
        try:
            shutil.rmtree("workspace_test")
            print("Cleanup: 'workspace_test' removed.")
        except Exception as e:
            print(f"Cleanup Error: {e}")

if __name__ == "__main__":
    test_safety_policy()
    test_micro_tasks()
    test_complex_autonomous_scenario()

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
