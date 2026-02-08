"""
Setup verification test for Sentinel.
Tests imports, class instantiation, and basic functionality.
"""
import sys
import os

print("=" * 60)
print(" SENTINEL SETUP VERIFICATION")
print("=" * 60)

print("\n[1/4] Checking imports...")
try:
    from audit_logger import audit_logger
    from executor_agent import SecurityValidator, Toolkit
    from orchestrator_agent import OrchestratorAgent
    from puter_bridge import PuterBridge
    print("      [OK] All imports successful")
except ImportError as e:
    print(f"      [FAIL] Import error: {e}")
    sys.exit(1)

print("\n[2/4] Checking class instantiation...")
try:
    v = SecurityValidator()
    t = Toolkit(v)
    o = OrchestratorAgent()
    b = PuterBridge()
    print("      [OK] All classes instantiate correctly")
except Exception as e:
    print(f"      [FAIL] Instantiation error: {e}")
    sys.exit(1)

print("\n[3/4] Checking file structure...")
required_files = [
    "puter_bridge.html",
    "puter_bridge.py",
    "orchestrator_agent.py",
    "executor_agent.py",
    "sentinel_gui.py",
]
missing = []
for f in required_files:
    if not os.path.exists(f):
        missing.append(f)
        
if missing:
    print(f"      [FAIL] Missing files: {', '.join(missing)}")
    sys.exit(1)
else:
    print("      [OK] All required files present")

print("\n[4/4] Checking Puter.js bridge...")
try:
    with open("puter_bridge.html", "r", encoding="utf-8") as f:
        content = f.read()
        if "js.puter.com/v2" in content and "deepseek" in content.lower():
            print("      [OK] Puter.js SDK properly configured")
        else:
            print("      [WARN] Bridge file may need updates")
except Exception as e:
    print(f"      [FAIL] Error reading bridge: {e}")
    sys.exit(1)

print("\n" + "=" * 60)
print(" SETUP VERIFICATION PASSED")
print("=" * 60)
print("\nTo run Sentinel:")
print("  python sentinel_gui.py")
print("\nNote: On first run, a browser window will open for Puter.com")
print("      authentication. Sign in to enable AI features.")
print("=" * 60)
