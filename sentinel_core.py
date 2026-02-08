import sys
from orchestrator_agent import OrchestratorAgent
from executor_agent import SecurityValidator, Toolkit, AdaptiveGridExecutor
from audit_logger import audit_logger

def main():
    print("Initializing Project Sentinel...")
    audit_logger.log_event("SYSTEM_STARTUP", "Sentinel core starting...")

    # Initialize Components
    try:
        orchestrator = OrchestratorAgent()
        validator = SecurityValidator()
        toolkit = Toolkit(validator)
        executor = AdaptiveGridExecutor(toolkit)
        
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
                executor.shutdown()
                break

            audit_logger.log_event("USER_QUERY", user_input)
            
            # 1. Orchestration (Brain)
            print("[SENTINEL] Thinking...")
            plan = orchestrator.generate_plan(user_input)
            
            if not plan or not plan.get("actions"):
                print(f"[SENTINEL] I have a thought, but no actions: {plan.get('thought', 'No thought provided.')}")
                continue

            print(f"\n[PLAN] {plan.get('thought')}")
            
            # 2. Pre-execution Validation & Confirmation
            actions_to_run = []
            for action in plan.get("actions", []):
                # Check for confirmation
                if validator.requires_confirmation(action):
                    print(f"\n[SENTINEL] Action Requirement: {action['type']}")
                    print(f"           Params: {action.get('params')}")
                    confirm = input("[SENTINEL] Confirm action (y/N): ").strip().lower()
                    if confirm != 'y':
                        print(f"[SENTINEL] Action {action.get('task_id', 'unnamed')} cancelled by user.")
                        audit_logger.log_event("ACTION_CANCELLED", action)
                        continue
                actions_to_run.append(action)

            if not actions_to_run:
                print("[SENTINEL] No actions to execute.")
                continue

            # 3. Execution (Adaptive Grid)
            print(f"[SENTINEL] Dispatching {len(actions_to_run)} actions to Adaptive Grid...")
            task_ids = executor.submit_plan(actions_to_run)
            
            # Wait for completion and show results
            results = executor.wait_for_tasks(task_ids)
            
            print("\n[EXECUTION RESULTS]")
            for tid, res in results.items():
                status = res.get("status", "unknown")
                result_val = res.get("result", "")
                error = res.get("error")
                
                status_color = "[SUCCESS]" if status == "completed" else f"[{status.upper()}]"
                print(f"Task {tid}: {status_color}")
                if result_val:
                    # Truncate long results for display
                    display_res = (result_val[:200] + '...') if isinstance(result_val, str) and len(result_val) > 200 else result_val
                    print(f"  Result: {display_res}")
                if error:
                    print(f"  Error: {error}")
                
                audit_logger.log_event("TASK_RESULT", {"task_id": tid, "status": status, "result": result_val, "error": error})

        except KeyboardInterrupt:
            print("\n[SENTINEL] Interrupted. Exiting.")
            executor.shutdown()
            break
        except Exception as e:
            print(f"[ERROR] An unexpected error occurred: {e}")
            audit_logger.log_event("RUNTIME_ERROR", str(e))

if __name__ == "__main__":
    main()
