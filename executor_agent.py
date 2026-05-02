import json
import os
import subprocess
import fnmatch
import psutil
import shutil
import time
import queue
import threading
import uuid
import shlex as shlex_module
from dataclasses import dataclass, field
from typing import Optional, Callable, Any, Dict, List
from enum import Enum
from audit_logger import audit_logger
from undo_manager import undo_manager

class ShellSession:
    """
    Manages a persistent shell process (PowerShell) for stateful command execution.
    Allows changing directories and maintaining variables across commands.
    """
    def __init__(self):
        self._process = None
        self._stdout_queue = queue.Queue()
        self._running = True
        self._start_process()


    def _start_process(self):
        """Starts the persistent PowerShell process."""
        try:
            self._running = True
            import shutil
            if shutil.which("powershell"):
                self._process = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "-"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    encoding='utf-8',
                    errors='replace'
                )
            else:
                # Mock process if powershell not available (e.g. Linux testing)
                from unittest.mock import MagicMock
                self._process = MagicMock()
                self._process.poll.return_value = None
                self._process.stdout.readline.return_value = ""

            self._reader_thread = threading.Thread(target=self._read_stdout, daemon=True, name="ShellReader")
            self._reader_thread.start()
            audit_logger.log_event("SHELL_START", "Persistent shell session started.")
        except Exception as e:
            audit_logger.log_event("SHELL_ERROR", f"Failed to start shell: {e}")
            # Do not raise to avoid crashing toolkit init in tests
            # raise
    def _read_stdout(self):
        """Background thread to read lines from PowerShell stdout and put them in a queue."""
        while self._running and self._process:
            try:
                line = self._process.stdout.readline()
                if line:
                    self._stdout_queue.put(line)
                elif self._process.poll() is not None:
                    break
            except Exception:
                break

    def execute(self, command: str, timeout: float = 60.0) -> str:
        """
        Executes a command in the persistent shell and returns the output.
        Uses a unique delimiter to detect command completion.
        """
        if not self._process or self._process.poll() is not None:
            self._start_process()

        # Clear the queue of any stale output
        while not self._stdout_queue.empty():
            try:
                self._stdout_queue.get_nowait()
            except queue.Empty:
                break

        # Generate a unique end-of-command marker
        marker = f"END_OF_CMD_{uuid.uuid4().hex}"
        
        # We wrap the command to ensure we catch errors and print the marker
        # We use a try/finally block in PowerShell to ensure the marker always prints
        wrapped_cmd = f"try {{ {command} }} catch {{ Write-Host 'Error: ' $_ }} finally {{ Write-Host '{marker}' }}\n"
        
        try:
            self._process.stdin.write(wrapped_cmd)
            self._process.stdin.flush()
            
            output = []
            start_time = time.time()
            
            while True:
                # Check for timeout
                if time.time() - start_time > timeout:
                    # Timeouts are tricky with persistent shells. 
                    # We need to kill the shell if it hangs.
                    self.restart()
                    return "".join(output) + f"\nError: Command timed out after {timeout}s. Shell restarted."
                
                try:
                    # Non-blocking read from queue with small timeout
                    line = self._stdout_queue.get(timeout=0.1)
                    stripped = line.strip()
                    if stripped == marker:
                        break
                    output.append(line)
                except queue.Empty:
                    # Check if process died
                    if self._process.poll() is not None:
                        return "".join(output) + "\nError: Shell process terminated unexpectedly."
                    continue
                    
            return "".join(output)
            
        except Exception as e:
            audit_logger.log_event("SHELL_EXEC_ERROR", f"Error executing '{command}': {e}")
            return f"Error executing command: {e}"

    def restart(self):
        """Restarts the shell process."""
        self.close()
        self._start_process()

    def close(self):
        """Terminates the shell process."""
        self._running = False
        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=2)
            except:
                try:
                    self._process.kill()
                except:
                    pass
            self._process = None




class LaneType(Enum):
    """Specialized lanes for parallel execution."""
    SYSTEM = "system"   # High priority, low latency
    IO = "io"           # File ops, network
    COMPUTE = "compute" # Heavy processing
    VISION = "vision"   # Screenshot, window list, browser
    UI = "ui"           # Typing, clicking

class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"

@dataclass
class LaneTask:
    """A task to be executed in the Adaptive Grid."""
    task_id: str
    action: Dict[str, Any]
    lane: LaneType
    depends_on: List[str] = field(default_factory=list)
    on_failure: str = "abort" # abort, retry, continue
    callback: Optional[Callable] = None
    on_task_complete: Optional[Callable] = None # New field
    result: Optional[str] = None
    status: TaskStatus = TaskStatus.PENDING
    completed: threading.Event = field(default_factory=threading.Event)
    error: Optional[str] = None

class LockManager:
    """Manages shared resource locks to prevent race conditions in parallel execution."""
    def __init__(self):
        self._locks: Dict[str, threading.Lock] = {}
        self._global_lock = threading.Lock()

    def get_lock(self, resource_id: str) -> threading.Lock:
        with self._global_lock:
            if resource_id not in self._locks:
                self._locks[resource_id] = threading.Lock()
            return self._locks[resource_id]

class AdaptiveGridExecutor:
    """
    Dynamic multi-lane executor for Project Sentinel.
    Supports parallel task execution with DAG dependency resolution.
    """
    def __init__(self, toolkit: 'Toolkit' = None):
        self._toolkit = toolkit
        self._lock_manager = LockManager()
        self._tasks: Dict[str, LaneTask] = {}
        self._queues: Dict[LaneType, queue.Queue] = {
            lane: queue.Queue() for lane in LaneType
        }
        self._running = True
        self._task_lock = threading.Lock()
        self._workers: List[threading.Thread] = []
        
        # Start workers for each lane
        for lane in LaneType:
            worker = threading.Thread(
                target=self._lane_worker, 
                args=(lane,), 
                daemon=True, 
                name=f"LaneWorker-{lane.value}"
            )
            worker.start()
            self._workers.append(worker)
            
        # Start the scheduler thread
        self._scheduler_thread = threading.Thread(
            target=self._scheduler, 
            daemon=True, 
            name="GridScheduler"
        )
        self._scheduler_thread.start()
        self.stop_requested = False
        audit_logger.log_event("GRID_STARTUP", f"Adaptive Grid initialized with {len(LaneType)} lanes.")

    def set_toolkit(self, toolkit: 'Toolkit'):
        self._toolkit = toolkit

    def _get_lane_for_action(self, action_type: str) -> LaneType:
        """Dynamic routing logic to assign actions to lanes."""
        if action_type in ["sys_query", "wait"]:
            return LaneType.SYSTEM
        elif action_type in ["file_read", "file_write", "command"]:
            return LaneType.IO
        elif action_type in ["vision"]:
            return LaneType.VISION
        elif action_type in ["ui_control", "app_control"]:
            return LaneType.UI
        elif action_type in ["browser"]:
            return LaneType.VISION # Browser is heavy on vision/UI
        return LaneType.COMPUTE

    def submit_plan(self, actions: List[Dict[str, Any]], callback: Callable = None, on_task_complete: Callable = None) -> List[str]:
        """Submits a list of actions (a DAG) to the grid."""
        task_ids = []
        self.stop_requested = False
        with self._task_lock:
            for action in actions:
                # Use provided task_id or generate one
                tid = action.get("task_id") or str(uuid.uuid4())[:8]
                
                # Allow overriding the lane in the action, otherwise use dynamic routing
                lane_override = action.get("lane")
                if lane_override and isinstance(lane_override, str):
                    try:
                        lane = LaneType(lane_override.lower())
                    except ValueError:
                        lane = self._get_lane_for_action(action.get("type", ""))
                else:
                    lane = self._get_lane_for_action(action.get("type", ""))
                
                task = LaneTask(
                    task_id=tid,
                    action=action,
                    lane=lane,
                    depends_on=action.get("depends_on", []),
                    on_failure=action.get("on_failure", "abort"),
                    callback=callback
                )
                task.on_task_complete = on_task_complete # Store completion callback
                self._tasks[tid] = task
                task_ids.append(tid)
                audit_logger.log_event("TASK_SUBMITTED", f"Task {tid} ({lane.value}) added to grid. Depends on: {task.depends_on}")
        
        return task_ids

    def _scheduler(self):
        """Monitors pending tasks and dispatches them to lanes when dependencies are met."""
        while self._running:
            if getattr(self, 'stop_requested', False):
                time.sleep(0.5)
                continue
            try:
                tasks_to_dispatch = []
                with self._task_lock:
                    for tid, task in self._tasks.items():
                        if task.status == TaskStatus.PENDING:
                            # Check dependencies
                            deps_met = True
                            for dep_id in task.depends_on:
                                dep_task = self._tasks.get(dep_id)
                                if not dep_task or dep_task.status != TaskStatus.COMPLETED:
                                    deps_met = False
                                    # If a dependency failed and we should abort
                                    if dep_task and dep_task.status == TaskStatus.FAILED:
                                        if task.on_failure == "abort":
                                            task.status = TaskStatus.SKIPPED
                                            task.completed.set()
                                            audit_logger.log_event("TASK_SKIPPED", f"Task {tid} skipped due to dependency failure ({dep_id})")
                                    break
                            
                            if deps_met:
                                tasks_to_dispatch.append(task)

                for task in tasks_to_dispatch:
                    with self._task_lock:
                        task.status = TaskStatus.RUNNING
                    self._queues[task.lane].put(task)
                    
                time.sleep(0.1) # Prevent busy waiting
            except Exception as e:
                audit_logger.log_event("SCHEDULER_ERROR", str(e))
                time.sleep(1)

    def _lane_worker(self, lane: LaneType):
        """Worker thread for a specific lane."""
        while self._running:
            try:
                task = self._queues[lane].get(timeout=1.0)
                
                audit_logger.log_event("LANE_EXECUTE", f"[{lane.value}] Executing task {task.task_id}")
                
                # Resource Locking (simplified: lock by file path if applicable)
                resource_id = None
                action_type = task.action.get("type")
                if action_type in ["file_read", "file_write"]:
                    resource_id = task.action.get("params", {}).get("path") or task.action.get("params", {}).get("filepath")
                
                lock = self._lock_manager.get_lock(resource_id) if resource_id else None
                
                try:
                    if lock: lock.acquire()
                    
                    if self._toolkit:
                        result = self._toolkit.execute_action(task.action, task.callback)
                        task.result = result
                        task.status = TaskStatus.COMPLETED
                    else:
                        task.result = "Error: Toolkit not configured"
                        task.status = TaskStatus.FAILED
                except Exception as e:
                    task.result = f"Error: {str(e)}"
                    task.error = str(e)
                    task.status = TaskStatus.FAILED
                    audit_logger.log_event("TASK_ERROR", f"Task {task.task_id} failed: {e}")
                finally:
                    if lock: lock.release()
                    task.completed.set()
                    
                    # Notify completion
                    if task.on_task_complete:
                        try:
                            task.on_task_complete(task.task_id, task.status, task.result, task.error)
                        except Exception as e:
                            audit_logger.log_event("CALLBACK_ERROR", f"Error in on_task_complete: {e}")
                            
                    self._queues[lane].task_done()
                    audit_logger.log_event("TASK_COMPLETE", f"Task {task.task_id} completed with status: {task.status.value}")
                
            except queue.Empty:
                continue
            except Exception as e:
                audit_logger.log_event("LANE_WORKER_ERROR", f"[{lane.value}] {e}")

    def wait_for_tasks(self, task_ids: List[str], timeout: float = 60.0) -> Dict[str, Any]:
        """Waits for a set of tasks to complete and returns their results."""
        results = {}
        start_time = time.time()
        
        for tid in task_ids:
            task = self._tasks.get(tid)
            if not task:
                results[tid] = {"status": "not_found"}
                continue
                
            remaining = max(0, timeout - (time.time() - start_time))
            if task.completed.wait(timeout=remaining):
                results[tid] = {
                    "status": task.status.value,
                    "result": task.result,
                    "error": task.error
                }
            else:
                results[tid] = {"status": "timeout"}
                
        return results

    def shutdown(self):
        self._running = False
        for worker in self._workers:
            worker.join(timeout=1.0)
        self._scheduler_thread.join(timeout=1.0)

class TaskType(Enum):
    """Legacy - for backward compatibility if needed."""
    READ = "read"
    WRITE = "write"
    COMMAND = "command"

class SecurityValidator:


    def _load_policy(self, path: str) -> dict:
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            audit_logger.log_event("SECURITY_ERROR", f"Policy file not found at {path}. Defaulting to lock-down mode.")
            return {"allowed_commands": [], "allowed_write_paths": [], "denied_keywords": [], "auto_confirm_actions": []}

    def __init__(self, policy_path: str = 'security_policy.json'):
        self.policy = self._load_policy(policy_path)
        self.granted_paths = set() # Dynamic runtime permissions
        self._is_admin = self._check_admin_status()

    def _check_admin_status(self) -> bool:
        import ctypes
        try:
            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        except:
            return False

    def grant_permission(self, path: str):
        """Grants runtime permission for a specific path."""
        abs_path = os.path.abspath(path)
        self.granted_paths.add(abs_path)
        audit_logger.log_event("SECURITY_GRANT", f"Runtime permission granted for: {abs_path}")


    def validate(self, action: dict) -> dict:
        """
        Validates a single action against the security policy.
        Returns a dict with {"allowed": bool, "risk": str, "reason": str}.
        """
        action_type = action.get("type")
        params = action.get("params", {})
        
        # 1. Global Keyword Blocklist Check
        for key, value in params.items():
            if isinstance(value, str):
                for keyword in self.policy.get("denied_keywords", []):
                    if keyword.lower() in value.lower():
                        audit_logger.log_event("SECURITY_BLOCK", f"Denied keyword '{keyword}' found in {key}: {value}")
                        return {"allowed": False, "risk": "CRITICAL", "reason": f"Contains denied keyword: {keyword}"}

        # 2. Action-Specific Checks
        if action_type == "command":
            cmd = params.get("command", "")
            return self._validate_command(cmd, admin_mode=self._is_admin)

        elif action_type == "file_write":
            filepath = params.get("filepath") or params.get("path", "")
            return self._validate_file_write(filepath)

        elif action_type == "file_read":
            # Read is generally SAFE unless it's a protected system file, but we'll treat as SAFE for now
            # unless we want to block reading sensitive keys.
            return {"allowed": True, "risk": "SAFE", "reason": "Read operation allowed"}

        elif action_type == "sys_query":
            return {"allowed": True, "risk": "SAFE", "reason": "System query allowed"}
        
        elif action_type == "app_control":
             return {"allowed": True, "risk": "MODERATE", "reason": "App control allowed but use caution"} # Moderate risk

        elif action_type == "browser":
             return {"allowed": True, "risk": "MODERATE", "reason": "Browser automation allowed"}

        elif action_type == "vision":
             return {"allowed": True, "risk": "SAFE", "reason": "Vision features allowed"}

        elif action_type == "ui_control":
             return {"allowed": True, "risk": "MODERATE", "reason": "UI control allowed"}

        elif action_type == "wait":
             return {"allowed": True, "risk": "SAFE", "reason": "Wait operation allowed"}

        # Check for tools in registry
        from tool_registry import tool_registry
        tool = tool_registry.get(action_type)
        if tool:
            risk = tool.risk_level
            return {"allowed": True, "risk": risk, "reason": f"Tool '{action_type}' from registry"}

        return {"allowed": False, "risk": "UNKNOWN", "reason": f"Unknown action type: {action_type}"}

    def _validate_command(self, cmd: str, admin_mode: bool = False) -> dict:
        """
        Validates a command string against security policy.
        Uses shlex parsing to detect dangerous shell operators.
        """
        # Phase 5: Security Hardening - Parse with shlex to detect operators
        dangerous_operators = ['|', '>', '>>', ';', '&&', '||', '`', '$(' ]
        
        if not admin_mode:
            for op in dangerous_operators:
                if op in cmd:
                    audit_logger.log_event("SECURITY_BLOCK", f"Dangerous operator '{op}' detected in: {cmd}")
                    return {
                        "allowed": False, 
                        "risk": "CRITICAL", 
                        "reason": f"Dangerous shell operator '{op}' detected. Use Admin Mode to bypass."
                    }
        
        # Parse command with shlex for structured validation
        try:
            parsed = shlex_module.split(cmd)
            if not parsed:
                return {"allowed": False, "risk": "CRITICAL", "reason": "Empty command"}
            base_cmd = parsed[0].lower()
        except ValueError as e:
            # shlex parsing failed (unbalanced quotes, etc.)
            audit_logger.log_event("SECURITY_WARNING", f"shlex parse failed for: {cmd} - {e}")
            # Fall back to simple splitting
            base_cmd = cmd.split()[0].lower() if cmd.split() else ""
        
        # Check for high risk commands
        for risky in self.policy.get("high_risk_commands", []):
            if risky.lower() in cmd.lower():
                 audit_logger.log_event("SECURITY_WARNING", f"High risk command detected: {cmd}")
                 return {"allowed": True, "risk": "CRITICAL", "reason": f"High risk command detected: {risky}"}
        
        # Allowlist check
        allowed_cmds = self.policy.get("allowed_commands", [])
        is_allowed = False
        
        if "*" in allowed_cmds:
            is_allowed = True
        else:
            for allowed_cmd in allowed_cmds:
                # Check against parsed base command for more accurate matching
                if base_cmd == allowed_cmd.lower() or cmd.lower().strip().startswith(allowed_cmd.lower()):
                    is_allowed = True
                    break
        
        if not is_allowed:
             audit_logger.log_event("SECURITY_BLOCK", f"Command not in allowed list: {cmd}")
             return {"allowed": False, "risk": "CRITICAL", "reason": "Command not in allowlist"}

        return {"allowed": True, "risk": "MODERATE", "reason": "Command in allowlist"}

    def _validate_file_write(self, filepath: str) -> dict:
        # Normalize path
        try:
            abs_path = os.path.abspath(filepath)
        except Exception:
             return {"allowed": False, "risk": "CRITICAL", "reason": "Invalid file path"}

        # 1. Protected Paths Check (Blacklist)
        for protected in self.policy.get("protected_paths", []):
            if fnmatch.fnmatch(filepath, protected) or fnmatch.fnmatch(os.path.basename(filepath), protected):
                audit_logger.log_event("SECURITY_BLOCK", f"Write access denied to PROTECTED path: {filepath}")
                return {"allowed": False, "risk": "CRITICAL", "reason": f"Path is protected: {protected}"}
            # Also check the absolute path
            if fnmatch.fnmatch(abs_path, protected) or fnmatch.fnmatch(abs_path.replace('\\', '/'), protected):
                audit_logger.log_event("SECURITY_BLOCK", f"Write access denied to PROTECTED path: {abs_path}")
                return {"allowed": False, "risk": "CRITICAL", "reason": f"Path is protected: {protected}"}

        # 2. Allowed Paths Check (Whitelist)
        # Check dynamic permissions first
        for granted in self.granted_paths:
            # Check if path is within granted path
            if abs_path.startswith(granted):
                return {"allowed": True, "risk": "SAFE", "reason": f"Path is dynamically granted: {granted}"}

        allowed_paths = self.policy.get("allowed_write_paths", [])
        is_allowed_path = False
        
        for pattern in allowed_paths:
            # If pattern is just a wildcard, allow all
            if pattern == "*":
                is_allowed_path = True
                break
            
            # Handle drive-based patterns like "C:/*" or "C:\\*"
            # Normalize pattern and path for comparison
            norm_pattern = pattern.replace('\\', '/').rstrip('/*').rstrip('\\*')
            norm_abs_path = abs_path.replace('\\', '/')
            
            # Check if pattern is a drive or directory prefix
            if norm_pattern.endswith(':'):
                # It's a drive pattern like "C:"
                if norm_abs_path.upper().startswith(norm_pattern.upper()):
                    is_allowed_path = True
                    break
            elif norm_abs_path.upper().startswith(norm_pattern.upper() + '/'):
                # It's a directory pattern
                is_allowed_path = True
                break
            elif norm_abs_path.upper() == norm_pattern.upper():
                # Exact match
                is_allowed_path = True
                break
            
            # Also try fnmatch as fallback
            if fnmatch.fnmatch(filepath, pattern) or fnmatch.fnmatch(abs_path, pattern):
                is_allowed_path = True
                break
            
        if not is_allowed_path:
            audit_logger.log_event("SECURITY_BLOCK", f"Write access denied to path (not in allowed list): {filepath}")
            return {"allowed": False, "risk": "CRITICAL", "reason": "Write path not in allowed list"}

        # 3. Path Traversal Check
        if ".." in filepath:
             audit_logger.log_event("SECURITY_BLOCK", f"Path traversal detected: {filepath}")
             return {"allowed": False, "risk": "CRITICAL", "reason": "Path traversal detected"}

        return {"allowed": True, "risk": "SAFE", "reason": "Write path allowed"}

    def requires_confirmation(self, action: dict, validation_result: dict = None) -> bool:
        """Returns True if the action requires user confirmation."""
        # IF validation failed (though usually we shouldn't even ask if it failed, but just in case)
        if validation_result and not validation_result["allowed"]:
            return False # It's blocked, so no confirmation needed (it won't run)

        risk = validation_result.get("risk", "UNKNOWN") if validation_result else "UNKNOWN"
        
        # CRITICAL always requires confirmation
        if risk == "CRITICAL":
            return True
            
        # 1. Check if the plan explicitly asked for it
        if action.get("user_confirmation_required", False):
            return True
        
        # 2. Check if the action type is in the auto-confirm list
        if action.get("type") in self.policy.get("auto_confirm_actions", []):
            return False
            
        # Default
        return True


class Toolkit:
    def __init__(self, security_validator: SecurityValidator):
        self.validator = security_validator
        self.shell = ShellSession()  # Initialize persistent shell
        self._browser = None  # Lazy-loaded browser toolkit
        self._launched_pids = {}

    def _get_browser(self):
        """Lazy-initialize the browser toolkit."""
        if self._browser is None:
            try:
                from browser_controller import BrowserToolkit
                self._browser = BrowserToolkit()
            except ImportError:
                return None
        return self._browser

    def execute_action(self, action: dict, output_callback=None) -> str:
        """
        Main entry point to execute a valid action.
        Assumes validation has already passed, but we double-check just in case.
        """
        validation = self.validator.validate(action)
        if not validation["allowed"]:
            return f"Error: Action blocked by security policy. Reason: {validation.get('reason', 'Unknown')}"

        action_type = action.get("type")
        params = action.get("params", {})

        try:
            if action_type == "command":
                # Use persistent shell for commands
                cmd = params.get("command")
                if params.get("run_as_admin", False):
                    return self.execute_admin_command(cmd)
                return self.shell.execute(cmd)
            elif action_type == "file_read":
                return self.read_file(params.get("filepath") or params.get("path"))
            elif action_type == "file_write":
                filepath = params.get("filepath") or params.get("path")
                return self.write_file(filepath, params.get("content"))
            elif action_type == "sys_query":
                # Enhanced system query
                return self.get_system_info(params.get("query_type", "general"))
            elif action_type == "app_control":
                sub_action = params.get("action") # launch or close
                app_name = params.get("app_name")
                if sub_action == "launch":
                    return self.launch_app(app_name)
                elif sub_action == "close":
                    return self.close_app(app_name)
                else:
                    return f"Error: Unknown app_control action '{sub_action}'"
            elif action_type == "vision":
                sub_action = params.get("action")  # screenshot, list_windows
                if sub_action == "screenshot":
                    return self.capture_screen(params.get("region"), params.get("save_path"))
                elif sub_action == "list_windows":
                    return self.list_windows()
                elif sub_action == "get_active":
                    return self.get_active_window()
                elif sub_action == "wait_for_window":
                    title_query = params.get("title")
                    timeout = params.get("timeout", 10)
                    return self.wait_for_window(title_query, timeout)
                else:
                    return f"Error: Unknown vision action '{sub_action}'"
            elif action_type == "browser":
                browser = self._get_browser()
                if not browser:
                    return "Error: Browser not available. Run 'pip install playwright && playwright install chromium'"
                sub_action = params.get("action")
                if sub_action == "navigate":
                    return browser.navigate(params.get("url"))
                elif sub_action == "click":
                    return browser.click(params.get("selector"))
                elif sub_action == "type":
                    return browser.type_text(params.get("selector"), params.get("text"))
                elif sub_action == "get_text":
                    return browser.get_text(params.get("selector", "body"))
                elif sub_action == "screenshot":
                    return browser.screenshot(params.get("save_path"))
                elif sub_action == "page_info":
                    return browser.get_page_info()
                elif sub_action == "close":
                    browser.close()
                    self._browser = None
                    return "Browser closed."
                else:
                    return f"Error: Unknown browser action '{sub_action}'"
            elif action_type == "ui_control":
                sub_action = params.get("action")
                if sub_action == "type_text":
                    return self.ui_type_text(params.get("text"), params.get("interval", 0.05))
                elif sub_action == "hotkey":
                    return self.ui_hotkey(params.get("keys", []))
                elif sub_action == "click":
                    return self.ui_click(params.get("x"), params.get("y"), params.get("button", "left"))
                elif sub_action == "move":
                    return self.ui_move(params.get("x"), params.get("y"))
                elif sub_action == "scroll":
                    return self.ui_scroll(params.get("clicks", 3))
                else:
                    return f"Error: Unknown ui_control action '{sub_action}'"
            elif action_type == "wait":
                seconds = params.get("seconds", 1)
                time.sleep(float(seconds))
                return f"Waited for {seconds} seconds."
            else:
                # Fallback to Tool Registry
                from tool_registry import tool_registry
                tool = tool_registry.get(action_type)
                if tool:
                    result = tool.execute(params, output_callback)
                    if result.success:
                        return result.output
                    else:
                        return f"Error: {result.error}"
                
                return f"Error: Unknown action type '{action_type}'"
        except Exception as e:
            audit_logger.log_event("EXECUTION_ERROR", str(e))
            return f"Error during execution: {str(e)}"

    def execute_command_legacy(self, command_str: str, output_callback=None) -> str:
        # Popen is safer than os.system; shell=True is needed for some built-ins but risky
        # We rely on Validator to screen dangerous patterns.
        
        # Split command for non-shell execution attempt
        import shlex
        parts = []
        use_shell = True
        executable_path = None
        
        try:
             parts = shlex.split(command_str)
             if parts:
                 exe = parts[0]
                 executable_path = shutil.which(exe)
                 if executable_path:
                     use_shell = False # We found the exe, so we can run directly
        except:
             pass # Fallback to shell if split fails

        # Force shell for internal cmds like 'dir', 'echo', 'type' that aren't executables
        if parts and parts[0].lower() in ["dir", "echo", "type", "copy", "del", "mkdir", "rmdir"]:
            use_shell = True

        try:
            audit_logger.log_event("EXEC_CMD_ATTEMPT", f"Cmd: '{command_str}' | Shell: {use_shell}")
            
            process_args = command_str if use_shell else parts
            
            process = subprocess.Popen(
                process_args,
                shell=use_shell,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,  # Line buffered
                encoding='utf-8', 
                errors='replace'
            )
            
            full_output = []
            
            # Real-time output loop
            if output_callback:
                for line in process.stdout:
                    output_callback(line)
                    full_output.append(line)
            else:
                # If no callback, just read all (blocking but compatible)
                for line in process.stdout:
                    full_output.append(line)
                    
            process.wait(timeout=10) # 10s timeout still applies to the process life
            
            return "".join(full_output)
            
        except subprocess.TimeoutExpired:
            process.kill()
            return "Error: Command timed out."
        except Exception as e:
            return f"Error executing command: {str(e)}"

    def execute_admin_command(self, command: str) -> str:
        """Executes a command with administrator privileges."""
        import ctypes
        import sys
        
        if self.is_admin():
            # Already admin, just run it in the shell
            return self.shell.execute(command)
            
        try:
            # Use ShellExecuteW to run as admin
            # We use powershell to run the command and then exit
            # Note: This is NOT persistent like the main shell
            python_exe = sys.executable
            # Wrap command to stay open if needed or just execute
            # For simplicity, we'll run it and capture output is hard from ShellExecute
            # So we'll use a temporary file to capture output if possible, 
            # but for now let's just trigger it.
            
            # Better way: Start-Process with -Verb RunAs in PowerShell
            admin_cmd = f"Start-Process powershell -ArgumentList '-NoProfile -Command {command}' -Verb RunAs"
            self.shell.execute(admin_cmd)
            return "Triggered Admin command. UAC prompt may have appeared. Output cannot be captured directly for security reasons."
        except Exception as e:
            return f"Error executing admin command: {str(e)}"

    def read_file(self, filepath: str) -> str:
        if not os.path.exists(filepath):
            return "Error: File not found."
        with open(filepath, 'r') as f:
            return f.read()

    def write_file(self, filepath: str, content: str) -> str:
        # Ensure directory exists if it's within sandbox (which Validator ensures)
        abs_path = os.path.abspath(filepath)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, 'w') as f:
            f.write(content)
        
        if os.path.exists(abs_path):
             return f"Successfully wrote to {abs_path}"
        else:
             return f"Error: Failed to verify creation of {abs_path}"

    def list_directory(self, dirpath: str) -> str:
        if not os.path.exists(dirpath):
            return "Error: Directory not found."
        return "\n".join(os.listdir(dirpath))

    def get_system_info(self, query_type="general") -> str:
        """
        Retrieves detailed system information using psutil.
        """
        import platform
        import ctypes
        
        info = []
        
        try:
            if query_type in ["general", "all"]:
                # Basic OS Info
                is_admin = False
                try:
                    is_admin = ctypes.windll.shell32.IsUserAnAdmin() != 0
                except:
                    pass
                
                info.append(f"System: {platform.system()} {platform.release()}")
                info.append(f"Machine: {platform.machine()}")
                info.append(f"Privilege: {'ADMIN' if is_admin else 'USER'}")
                info.append(f"Python: {platform.python_version()}")

            if query_type in ["cpu", "general", "all"]:
                # CPU
                cpu_percent = psutil.cpu_percent(interval=0.1)
                cpu_freq = psutil.cpu_freq()
                cpu_count = psutil.cpu_count()
                info.append(f"CPU Usage: {cpu_percent}%")
                info.append(f"CPU Cores: {cpu_count}")
                if cpu_freq:
                    info.append(f"CPU Freq: {cpu_freq.current:.2f}Mhz")

            if query_type in ["memory", "ram", "general", "all"]:
                # Memory
                mem = psutil.virtual_memory()
                info.append(f"Memory: {mem.percent}% used ({mem.used // (1024*1024)}MB / {mem.total // (1024*1024)}MB)")

            if query_type in ["disk", "storage", "general", "all"]:
                # Disk
                for part in psutil.disk_partitions():
                    try:
                        usage = psutil.disk_usage(part.mountpoint)
                        info.append(f"Disk ({part.mountpoint}): {usage.percent}% used ({usage.free // (1024*1024*1024)}GB free)")
                    except PermissionError:
                        continue

            if query_type in ["process", "processes"]:
                # Top 5 processes by CPU
                procs = []
                for p in psutil.process_iter(['pid', 'name', 'cpu_percent']):
                    try:
                        procs.append(p.info)
                    except:
                        pass
                # Sort by cpu_percent desc
                procs.sort(key=lambda x: x['cpu_percent'] or 0, reverse=True)
                info.append("Top 5 Processes by CPU:")
                for p in procs[:5]:
                    info.append(f"  - {p['name']} (PID: {p['pid']}) - {p['cpu_percent']}%")

        except Exception as e:
            return f"Error gathering system info: {str(e)}"

        return "\n".join(info)

    def launch_app(self, app_name: str) -> str:
        """Attempts to launch an application and focus its window."""
        try:
            # 1. Snapshot existing windows
            try:
                import pygetwindow as gw
                existing_windows = set(w._hWnd for w in gw.getAllWindows())
            except ImportError:
                existing_windows = None
                audit_logger.log_event("LAUNCH_WARN", "pygetwindow not found, skipping focus logic")

            # 2. Launch the app
            launched = False
            if shutil.which(app_name):
                proc = subprocess.Popen(app_name)
                if not hasattr(self, '_launched_pids'): self._launched_pids = {}
                self._launched_pids.setdefault(app_name.lower(), []).append(proc.pid)
                launched = True
            else:
                try:
                    proc = subprocess.Popen(app_name, shell=True)
                    if not hasattr(self, '_launched_pids'): self._launched_pids = {}
                    self._launched_pids.setdefault(app_name.lower(), []).append(proc.pid)
                    launched = True
                except Exception:
                    pass
            
            if not launched:
                 return f"Could not find application '{app_name}' in PATH."

            # 3. Wait for new window and focus
            if existing_windows is not None:
                import time
                for _ in range(20): # Wait up to 10 seconds
                    time.sleep(0.5)
                    current_windows = gw.getAllWindows()
                    new_windows = [w for w in current_windows if w._hWnd not in existing_windows and w.visible and w.title]
                    
                    if new_windows:
                        target = new_windows[0]
                        try:
                            # Additional small delay to let the app initialize its UI
                            time.sleep(0.5)
                            target.activate()
                            audit_logger.log_event("LAUNCH_FOCUS", f"Focused new window: {target.title}")
                            return f"Launched {app_name} and focused window '{target.title}'."
                        except Exception as e:
                            if "Error code from Windows: 0" in str(e):
                                audit_logger.log_event("LAUNCH_FOCUS", f"Focused new window (with benign error): {target.title}")
                                return f"Launched {app_name} and focused window '{target.title}'."
                            return f"Launched {app_name}, found '{target.title}' but failed to focus: {e}"
            else:
                import time
                time.sleep(3) # Dumb wait if no pygetwindow (increased from 2s)

            return f"Launched {app_name} successfully (window focus not verified)."

        except Exception as e:
            return f"Error launching app: {str(e)}"

    def close_app(self, app_name: str) -> str:
        """Attempts to close an application by name."""
        killed_count = 0
        try:
            # 1. Tracked PIDs (not implemented in the provided snippet but we'll add it)
            if hasattr(self, '_launched_pids'):
                for pid in list(self._launched_pids.get(app_name.lower(), [])):
                    try:
                        os.kill(pid, 9)
                        killed_count += 1
                        self._launched_pids[app_name.lower()].remove(pid)
                    except:
                        pass

            # 2. OS Utilities
            import subprocess
            if os.name == 'nt':
                try:
                    subprocess.run(["taskkill", "/F", "/IM", f"{app_name}.exe", "/T"], check=True, capture_output=True)
                    killed_count += 1
                except subprocess.CalledProcessError:
                    pass
            else:
                try:
                    subprocess.run(["pkill", "-9", "-f", app_name], check=True, capture_output=True)
                    killed_count += 1
                except subprocess.CalledProcessError:
                    pass

            if killed_count > 0:
                return f"Terminated {killed_count} instance(s) of {app_name} via OS utilities."

            # 3. psutil fallback
            for p in psutil.process_iter(['pid', 'name']):
                if p.info['name'] and app_name.lower() in p.info['name'].lower():
                    try:
                        os.kill(p.info['pid'], 9) # Force kill
                        killed_count += 1
                    except PermissionError:
                        return f"Found {app_name} but permission denied to kill it."
                    except Exception as e:
                        pass
            
            if killed_count > 0:
                return f"Terminated {killed_count} instance(s) of {app_name}."
            else:
                return f"No running process found matching '{app_name}'."
        except Exception as e:
            return f"Error closing app: {str(e)}"

    def is_admin(self) -> bool:
        import ctypes
        try:
            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        except:
            return False

    def restart_as_admin(self):
        """Restarts the current script with Administrator privileges."""
        import sys
        import ctypes
        
        if self.is_admin():
            return "Already running as Admin."
            
        # Get the path to the python interpreter and the script
        python_exe = sys.executable
        script_file = sys.argv[0]
        params = " ".join(sys.argv[1:])
        
        try:
            # shell32.ShellExecuteW(hwnd, operation, file, params, dir, show_cmd)
            # "runas" verb prompts the UAC dialog
            ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", python_exe, f'"{script_file}" {params}', None, 1)
            if ret > 32:
                # Success, the new process is starting, so we exit this one
                sys.exit(0)
            else:
                return f"Error: Failed to elevate privileges. Code: {ret}"
        except Exception as e:
            return f"Error requesting Admin access: {str(e)}"

    def capture_screen(self, region: dict = None, save_path: str = None) -> str:
        """
        Captures a screenshot of the entire screen or a specific region.
        
        Args:
            region: Optional dict with keys 'left', 'top', 'width', 'height'
            save_path: Optional path to save the image. If None, saves to Sentinel_Sandbox.
        
        Returns:
            Path to the saved screenshot or error message.
        """
        try:
            import mss
            from PIL import Image
            from datetime import datetime
            
            with mss.mss() as sct:
                if region:
                    # Capture specific region
                    monitor = {
                        "left": region.get("left", 0),
                        "top": region.get("top", 0),
                        "width": region.get("width", 800),
                        "height": region.get("height", 600)
                    }
                else:
                    # Capture entire primary monitor
                    monitor = sct.monitors[1]  # Primary monitor (0 is "all monitors")
                
                screenshot = sct.grab(monitor)
                
                # Convert to PIL Image
                img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
                
                # Determine save path
                if not save_path:
                    sandbox_dir = os.path.join(os.path.dirname(__file__), "Sentinel_Sandbox")
                    os.makedirs(sandbox_dir, exist_ok=True)
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    save_path = os.path.join(sandbox_dir, f"screenshot_{timestamp}.png")
                
                img.save(save_path)
                audit_logger.log_event("VISION_SCREENSHOT", f"Screenshot saved to: {save_path}")
                return f"Screenshot saved to: {save_path}"
                
        except ImportError as e:
            return f"Error: Missing dependency. Run 'pip install mss Pillow'. Details: {e}"
        except Exception as e:
            audit_logger.log_event("VISION_ERROR", f"Screenshot failed: {e}")
            return f"Error capturing screenshot: {str(e)}"

    def list_windows(self) -> str:
        """
        Lists all visible windows with their titles.
        
        Returns:
            Formatted string listing all open windows.
        """
        try:
            import pygetwindow as gw
            
            windows = gw.getAllWindows()
            visible_windows = [w for w in windows if w.title and w.visible]
            
            if not visible_windows:
                return "No visible windows found."
            
            result = ["Open Windows:"]
            for i, window in enumerate(visible_windows, 1):
                # Get window info
                title = window.title[:60] + "..." if len(window.title) > 60 else window.title
                size = f"{window.width}x{window.height}"
                pos = f"({window.left}, {window.top})"
                result.append(f"  {i}. {title}")
                result.append(f"     Size: {size}, Position: {pos}")
            
            audit_logger.log_event("VISION_WINDOWS", f"Listed {len(visible_windows)} windows")
            return "\n".join(result)
            
        except ImportError as e:
            return f"Error: Missing dependency. Run 'pip install pygetwindow'. Details: {e}"
        except Exception as e:
            audit_logger.log_event("VISION_ERROR", f"List windows failed: {e}")
            return f"Error listing windows: {str(e)}"

    def get_active_window(self) -> str:
        """Gets information about the currently active/focused window."""
        try:
            import pygetwindow as gw
            
            active = gw.getActiveWindow()
            if not active:
                return "No active window detected."
            
            return f"Active Window: {active.title}\nSize: {active.width}x{active.height}\nPosition: ({active.left}, {active.top})"
            
        except ImportError as e:
            return f"Error: Missing dependency. Run 'pip install pygetwindow'. Details: {e}"
        except Exception as e:
            return f"Error getting active window: {str(e)}"

    def wait_for_window(self, title_query: str, timeout: int = 10) -> str:
        """
        Polls until a window containing title_query appears.
        
        Args:
            title_query: Partial title to look for
            timeout: Max seconds to wait
        """
        if not title_query:
            return "Error: No window title provided to wait for."
            
        try:
            import pygetwindow as gw
            import time
            
            start_time = time.time()
            while time.time() - start_time < timeout:
                windows = gw.getAllWindows()
                for w in windows:
                    if title_query.lower() in w.title.lower() and w.visible:
                        try:
                            w.activate()
                            return f"Success: Window '{w.title}' found and focused."
                        except Exception:
                            return f"Success: Window '{w.title}' found but could not be focused."
                time.sleep(0.5)
            
            return f"Timeout: Window containing '{title_query}' did not appear after {timeout} seconds."
            
        except ImportError:
            return "Error: pygetwindow not installed."
        except Exception as e:
            return f"Error during window wait: {str(e)}"

    # ========== UI Control Methods (pyautogui) ==========
    
    def ui_type_text(self, text: str, interval: float = 0.02) -> str:
        """
        Types text using keyboard simulation.
        
        Args:
            text: The text to type
            interval: Delay between keystrokes (seconds)
        """
        try:
            import pyautogui
            import time
            
            # Safety: Give user time to process the window activation
            time.sleep(1.0)
            
            # Type the text
            pyautogui.typewrite(text, interval=interval) if text.isascii() else pyautogui.write(text)
            
            audit_logger.log_event("UI_TYPE", f"Typed {len(text)} characters")
            return f"Typed {len(text)} characters successfully."
            
        except ImportError:
            return "Error: pyautogui not installed. Run 'pip install pyautogui'"
        except Exception as e:
            return f"Error typing text: {str(e)}"

    def ui_hotkey(self, keys: list) -> str:
        """
        Presses a keyboard shortcut (e.g., ['ctrl', 'c'] for copy).
        
        Args:
            keys: List of keys to press together
        """
        try:
            import pyautogui
            
            if not keys:
                return "Error: No keys specified"
            
            pyautogui.hotkey(*keys)
            
            key_combo = '+'.join(keys)
            audit_logger.log_event("UI_HOTKEY", f"Pressed: {key_combo}")
            return f"Pressed hotkey: {key_combo}"
            
        except ImportError:
            return "Error: pyautogui not installed. Run 'pip install pyautogui'"
        except Exception as e:
            return f"Error pressing hotkey: {str(e)}"

    def ui_click(self, x: int = None, y: int = None, button: str = "left") -> str:
        """
        Clicks the mouse at specified coordinates or current position.
        
        Args:
            x: X coordinate (None = current position)
            y: Y coordinate (None = current position)
            button: 'left', 'right', or 'middle'
        """
        try:
            import pyautogui
            
            if x is not None and y is not None:
                pyautogui.click(x, y, button=button)
                audit_logger.log_event("UI_CLICK", f"Clicked {button} at ({x}, {y})")
                return f"Clicked {button} button at ({x}, {y})"
            else:
                pyautogui.click(button=button)
                pos = pyautogui.position()
                audit_logger.log_event("UI_CLICK", f"Clicked {button} at current position")
                return f"Clicked {button} button at current position ({pos.x}, {pos.y})"
            
        except ImportError:
            return "Error: pyautogui not installed. Run 'pip install pyautogui'"
        except Exception as e:
            return f"Error clicking: {str(e)}"

    def ui_move(self, x: int, y: int) -> str:
        """Moves the mouse to specified coordinates."""
        try:
            import pyautogui
            
            pyautogui.moveTo(x, y, duration=0.3)
            audit_logger.log_event("UI_MOVE", f"Moved mouse to ({x}, {y})")
            return f"Moved mouse to ({x}, {y})"
            
        except ImportError:
            return "Error: pyautogui not installed. Run 'pip install pyautogui'"
        except Exception as e:
            return f"Error moving mouse: {str(e)}"

    def ui_scroll(self, clicks: int = 3) -> str:
        """
        Scrolls the mouse wheel.
        
        Args:
            clicks: Positive = up, Negative = down
        """
        try:
            import pyautogui
            
            pyautogui.scroll(clicks)
            direction = "up" if clicks > 0 else "down"
            audit_logger.log_event("UI_SCROLL", f"Scrolled {direction} by {abs(clicks)}")
            return f"Scrolled {direction} by {abs(clicks)} clicks"
            
        except ImportError:
            return "Error: pyautogui not installed. Run 'pip install pyautogui'"
        except Exception as e:
            return f"Error scrolling: {str(e)}"

    def ui_press_key(self, key: str) -> str:
        """Presses a single key (e.g., 'enter', 'tab', 'escape')."""
        try:
            import pyautogui
            
            pyautogui.press(key)
            audit_logger.log_event("UI_PRESS", f"Pressed key: {key}")
            return f"Pressed key: {key}"
            
        except ImportError:
            return "Error: pyautogui not installed. Run 'pip install pyautogui'"
        except Exception as e:
            return f"Error pressing key: {str(e)}"
