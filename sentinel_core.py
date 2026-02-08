import sys
from orchestrator_agent import OrchestratorAgent
from executor_agent import SecurityValidator, Toolkit
# Note: In previous step I defined classes SecurityValidator and Toolkit in executor_agent.py directly.
# Let me fix the import to match what I wrote.
from executor_agent import SecurityValidator, Toolkit
from audit_logger import audit_logger

def main():
    print("Initializing Project Sentinel...")
    audit_logger.log_event("SYSTEM_STARTUP", "Sentinel core starting...")

    # Initialize Components
    try:
        orchestrator = OrchestratorAgent()
        validator = SecurityValidator()
        toolkit = Toolkit(validator)
        
        is_admin_mode = toolkit.is_admin()
        status_msg = "ADMIN MODE" if is_admin_mode else "User Mode (Safe)"
        
        print(f"[SENTINEL] System ready. Brain (Puter AI) connected. Hands (Executor) secured.")
        print(f"[SENTINEL] Status: {status_msg}")
        
        if not is_admin_mode:
            print("[NOTICE] You are running without Administrator privileges. Some commands may fail.")
            
    except Exception as e:
        print(f"[FATAL ERROR] Failed to initialize: {e}")
        audit_logger.log_event("STARTUP_ERROR", str(e))
        return

    print("Type 'exit' or 'quit' to stop.")

    prompt_symbol = "[SENTINEL:ADMIN]>" if is_admin_mode else "[SENTINEL:USER]>"

    while True:
        try:
            user_input = input(f"\n{prompt_symbol} ").strip()
            if not user_input:
                continue
            
            if user_input.lower() in ("exit", "quit"):
                print("[SENTINEL] Shutting down.")
                audit_logger.log_event("SYSTEM_SHUTDOWN", "User requested exit.")
                break

            audit_logger.log_event("USER_QUERY", user_input)
            
            # 1. Orchestration (Brain)
            print("[SENTINEL] Thinking...")
            plan = orchestrator.generate_plan(user_input)
            
            if not plan or not plan.get("actions"):
                print(f"[SENTINEL] I have a thought, but no actions: {plan.get('thought', 'No thought provided.')}")
                continue

            print(f"\n[PLAN] {plan.get('thought')}")
            
            # 2. Execution (Hands)
            for action in plan.get("actions", []):
                # Check for confirmation
                if validator.requires_confirmation(action):
                    print(f"\n[SENTINEL] Action Requirement: {action['type']}")
                    print(f"           Params: {action.get('params')}")
                    confirm = input("[SENTINEL] Confirm action (y/N): ").strip().lower()
                    if confirm != 'y':
                        print("[SENTINEL] Action cancelled by user.")
                        audit_logger.log_event("ACTION_CANCELLED", action)
                        continue
                
                # Execute
                print(f"[EXECUTING] {action['type']}...")
                result = toolkit.execute_action(action)
                print(f"[RESULT] {result}")
                audit_logger.log_event("ACTION_RESULT", {"action": action, "result": result})

        except KeyboardInterrupt:
            print("\n[SENTINEL] Interrupted. Exiting.")
            break
        except Exception as e:
            print(f"[ERROR] An unexpected error occurred: {e}")
            audit_logger.log_event("RUNTIME_ERROR", str(e))

if __name__ == "__main__":
    main()
