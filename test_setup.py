import sys
import os
from dotenv import load_dotenv

print("Checking environment...")
load_dotenv()
if not os.getenv("GEMINI_API_KEY"):
    print("FAILED: GEMINI_API_KEY not found.")
    sys.exit(1)

print("Checking imports...")
try:
    import google.generativeai
    from audit_logger import audit_logger
    from executor_agent import SecurityValidator, Toolkit
    from orchestrator_agent import OrchestratorAgent
    print("Imports successful.")
except ImportError as e:
    print(f"FAILED: Import error: {e}")
    sys.exit(1)

print("Checking class instantiation...")
try:
    v = SecurityValidator()
    t = Toolkit(v)
    # Don't instantiate OrchestratorAgent fully as it might make a network call or fail if key is bad, 
    # but strictly speaking we want to test if it *can* be instantiated.
    # We'll try it.
    o = OrchestratorAgent()
    print("Instantiation successful.")
except Exception as e:
    print(f"FAILED: Instantiation error: {e}")
    sys.exit(1)

print("Smoke test PASSED.")
