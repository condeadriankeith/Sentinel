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
from typing import Optional, Callable, Any, Dict
from enum import Enum
from audit_logger import audit_logger
from undo_manager import undo_manager


class TaskType(Enum):
    """Types of tasks for the Lane Queue."""
    READ = "read"
    WRITE = "write"
    COMMAND = "command"


@dataclass
class LaneTask:
    """A task to be executed in the Lane Queue."""
    task_id: str
    task_type: TaskType
    action: Dict[str, Any]
    callback: Optional[Callable] = None
    result: Optional[str] = None
    completed: threading.Event = field(default_factory=threading.Event)


class LaneQueue:
    """
    Strict FIFO queue for serialized tool execution.
    Implements the "Lane" pattern to prevent race conditions.
    
    Key constraints:
    - All tasks executed serially (one at a time)
    - Write operations block subsequent reads until complete
    - Provides task_id for tracking and status queries
    """
    
    def __init__(self, toolkit: 'Toolkit' = None):
        self._queue: queue.Queue[LaneTask] = queue.Queue()
        self._lock = threading.Lock()
        self._write_pending = False
        self._current_task: Optional[LaneTask] = None
        self._toolkit = toolkit
        self._running = True
        self._worker_thread = threading.Thread(target=self._worker, daemon=True, name="LaneWorker")
        self._worker_thread.start()
        
    def set_toolkit(self, toolkit: 'Toolkit'):
        """Set the toolkit after initialization (for circular dependency)."""
        self._toolkit = toolkit
    
    def enqueue(self, action: dict, callback: Callable = None) -> str:
        """
        Add a task to the queue.
        
        Args:
            action: The action dict to execute
            callback: Optional callback for streaming output
            
        Returns:
            task_id: Unique identifier for tracking this task
        """
        task_id = str(uuid.uuid4())[:8]
        
        # Determine task type
        action_type = action.get("type", "")
        if action_type in ["file_write"]:
            task_type = TaskType.WRITE
        elif action_type in ["file_read", "sys_query"]:
            task_type = TaskType.READ
        else:
            task_type = TaskType.COMMAND
            
        task = LaneTask(
            task_id=task_id,
            task_type=task_type,
            action=action,
            callback=callback
        )
        
        with self._lock:
            if task_type == TaskType.WRITE:
                self._write_pending = True
                
        self._queue.put(task)
        audit_logger.log_event("LANE_ENQUEUE", f"Task {task_id} ({task_type.value}) added to queue")
        
        return task_id
    
    def enqueue_and_wait(self, action: dict, callback: Callable = None, timeout: float = 30.0) -> str:
        """
        Add a task to the queue and wait for completion.
        
        Args:
            action: The action dict to execute
            callback: Optional callback for streaming output
            timeout: Maximum time to wait (seconds)
            
        Returns:
            Result string from the executed action
        """
        task_id = str(uuid.uuid4())[:8]
        
        action_type = action.get("type", "")
        if action_type in ["file_write"]:
            task_type = TaskType.WRITE
        elif action_type in ["file_read", "sys_query"]:
            task_type = TaskType.READ
        else:
            task_type = TaskType.COMMAND
            
        task = LaneTask(
            task_id=task_id,
            task_type=task_type,
            action=action,
            callback=callback
        )
        
        with self._lock:
            if task_type == TaskType.WRITE:
                self._write_pending = True
                
        self._queue.put(task)
        audit_logger.log_event("LANE_ENQUEUE", f"Task {task_id} ({task_type.value}) added to queue (blocking)")
        
        # Wait for completion
        if task.completed.wait(timeout=timeout):
            return task.result or "Task completed"
        else:
            return f"Error: Task {task_id} timed out after {timeout}s"
    
    def get_queue_status(self) -> dict:
        """Get current queue status."""
        with self._lock:
            return {
                "queue_size": self._queue.qsize(),
                "write_pending": self._write_pending,
                "current_task": self._current_task.task_id if self._current_task else None
            }
    
    def _worker(self):
        """Background worker that processes tasks serially."""
        while self._running:
            try:
                # Block until a task is available (with timeout for clean shutdown)
                try:
                    task = self._queue.get(timeout=1.0)
                except queue.Empty:
                    continue
                
                with self._lock:
                    self._current_task = task
                
                audit_logger.log_event("LANE_EXECUTE", f"Executing task {task.task_id}")
                
                try:
                    if self._toolkit:
                        result = self._toolkit.execute_action(task.action, task.callback)
                        task.result = result
                    else:
                        task.result = "Error: Toolkit not configured"
                except Exception as e:
                    task.result = f"Error: {str(e)}"
                    audit_logger.log_event("LANE_ERROR", f"Task {task.task_id} failed: {e}")
                
                with self._lock:
                    # Clear write pending flag if this was a write
                    if task.task_type == TaskType.WRITE:
                        self._write_pending = False
                    self._current_task = None
                
                # Signal completion
                task.completed.set()
                self._queue.task_done()
                
                audit_logger.log_event("LANE_COMPLETE", f"Task {task.task_id} completed")
                
            except Exception as e:
                audit_logger.log_event("LANE_WORKER_ERROR", str(e))
    
    def shutdown(self):
        """Gracefully shutdown the worker thread."""
        self._running = False
        self._worker_thread.join(timeout=5.0)



class SecurityValidator:
    def __init__(self, policy_path: str = 'security_policy.json'):
        self.policy = self._load_policy(policy_path)

    def _load_policy(self, path: str) -> dict:
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            audit_logger.log_event("SECURITY_ERROR", f"Policy file not found at {path}. Defaulting to lock-down mode.")
            return {"allowed_commands": [], "allowed_write_paths": [], "denied_keywords": [], "auto_confirm_actions": []}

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
            return self._validate_command(cmd)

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
                return self.execute_command(params.get("command"), output_callback)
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
            else:
                return f"Error: Unknown action type '{action_type}'"
        except Exception as e:
            audit_logger.log_event("EXECUTION_ERROR", str(e))
            return f"Error during execution: {str(e)}"

    def execute_command(self, command_str: str, output_callback=None) -> str:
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
        """Attempts to launch an application."""
        # Simple attempt: just try running it as a command
        # Ideally we'd look up the path, but 'calc', 'notepad', 'explorer' work directly.
        try:
            # We use start command or direct subprocess
            # shutil.which checks if it's in PATH
            if shutil.which(app_name):
                subprocess.Popen(app_name)
                return f"Launched {app_name} successfully."
            else:
                # Try common Windows apps via 'start' in shell
                # Note: 'start' is a shell command, so we need shell=True
                # But subprocess.Popen with shell=True and the app name might work if valid.
                try:
                    subprocess.Popen(app_name, shell=True)
                    return f"Attempted to launch {app_name} via shell."
                except Exception:
                    pass
                return f"Could not find application '{app_name}' in PATH."
        except Exception as e:
            return f"Error launching app: {str(e)}"

    def close_app(self, app_name: str) -> str:
        """Attempts to close an application by name."""
        killed_count = 0
        try:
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
