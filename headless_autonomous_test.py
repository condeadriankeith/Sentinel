import json
import time
import os
from orchestrator_agent import OrchestratorAgent
from executor_agent import SecurityValidator, Toolkit

def test_autonomous_loop():
    print("--- Starting Headless Autonomous Stress Test ---")
    
    # Setup
    orchestrator = OrchestratorAgent()
    validator = SecurityValidator()
    toolkit = Toolkit(validator)
    
    # Task: Complex chain
    # 1. Create a file named 'temp_calc.py' that prints "Calculation Result: 42"
    # 2. Run that file.
    # 3. Read the output (which we will simulate feeding back).
    # 4. Delete the file.
    
    initial_query = "Create a python script 'temp_calc.py' that prints 'Calculation Result: 42', then run it, and finally delete it."
    
    history = []
    current_prompt = initial_query
    
    MAX_STEPS = 10
    step = 0
    
    while step < MAX_STEPS:
        step += 1
        print(f"\n[Step {step}] Query: {current_prompt}")
        
        # 1. Plan
        # We assume generate_plan (sync) for this test, as streaming logic is mostly UI related
        # But our Orchestrator uses stream for the GUI. Let's use generate_plan.
        plan = orchestrator.generate_plan(current_prompt, history=history)
        
        print(f"[Brain] Thought: {plan.get('thought')}")
        print(f"[Brain] Status: {plan.get('status')}")
        
        # Add model turn to history
        history.append({"role": "user", "content": current_prompt}) # Add user prompt to history
        history.append({"role": "model", "content": json.dumps(plan)})
        
        actions = plan.get("actions", [])
        results = []
        
        # 2. Execute
        for action in actions:
            print(f"[Hands] Executing: {action['type']} -> {action.get('params')}")
            res = toolkit.execute_action(action)
            print(f"[Result] {res}")
            results.append(f"Action: {action['type']}\nResult: {res}")
        
        # 3. Loop Logic
        status = plan.get("status", "completed")
        
        if status == "completed":
            print("\n[SUCCESS] Autonomous Task Completed.")
            break
        elif status == "working":
            # Feed result back as next prompt
            feedback = "\n".join(results)
            current_prompt = f"Previous Step Results:\n{feedback}\n\nProceed with the next step."
            print("[Loop] Feeding back results...")
        else:
             print(f"[Pause] Status is {status}")
             break
             
        time.sleep(1) # Polite delay
        
    if step >= MAX_STEPS:
        print("\n[FAILED] Reached max steps without completion.")

if __name__ == "__main__":
    test_autonomous_loop()
