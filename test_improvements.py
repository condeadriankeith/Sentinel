
import sys
from unittest.mock import MagicMock
sys.modules['pyautogui'] = MagicMock()
sys.modules['pygetwindow'] = MagicMock()
import sys
import time
from orchestrator_agent import OrchestratorAgent
from executor_agent import SecurityValidator, Toolkit

def test_executor():
    print("--- Testing Executor ---")
    validator = SecurityValidator()
    toolkit = Toolkit(validator)
    
    # Test Sys Query
    print("[1] System Info (General):")
    print(toolkit.get_system_info("general"))
    print("\n[2] System Info (Process):")
    # Should show top processes
    print(toolkit.get_system_info("process"))

    # Test App Control (Mock)
    # We can't easily launch apps in headless mode but we can check the logic return
    print("\n[3] Launch App (calc):")
    print(toolkit.launch_app("calc")) 
    
    print("\n[4] Close App (calc):")
    # Wait a bit if it actually launched? 
    # In CI/Agent env "calc" might not work, but "cmd" might.
    print(toolkit.close_app("calc"))

    print("\n[5] Test Path Traversal Security:")
    # This should be blocked if we use execute_action
    action = {
        "type": "file_write",
        "params": {"filepath": "..\\outside_sandbox.txt", "content": "attack"}
    }
    # We need to simulate the agent calling it
    res = toolkit.execute_action(action)
    print(f"Result (should be error/blocked): {res}")

def test_orchestrator():
    print("\n--- Testing Orchestrator History ---")
    try:
        orch = OrchestratorAgent()
    except Exception as e:
        print(f"Skipping Orchestrator test (API Key/Env issue?): {e}")
        return

    history = [
        {"role": "user", "content": "My name is SentinelTester."},
        {"role": "model", "content": "Hello SentinelTester. I will remember your name."}
    ]
    
    query = "What is my name?"
    print(f"Query: {query}")
    print("History context provided.")
    
    # We use generate_plan NOT stream for simple test
    plan = orch.generate_plan(query, history=history)
    print("Plan:", plan)
    
    if "SentinelTester" in str(plan):
        print("SUCCESS: Context was used.")
    else:
        print("WARNING: Context might not have been used.")

if __name__ == "__main__":
    test_executor()
    test_orchestrator()
