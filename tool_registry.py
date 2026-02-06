"""
Tool Registry System for Project Sentinel
Provides a modular, extensible architecture for adding new tools.
"""
import os
import subprocess
import webbrowser
from abc import ABC, abstractmethod
from typing import Dict, Any, Callable, Optional, List
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ToolResult:
    """Standardized result from tool execution."""
    success: bool
    output: str
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseTool(ABC):
    """Abstract base class for all Sentinel tools."""
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier for the tool."""
        pass
    
    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description of what the tool does."""
        pass
    
    @property
    def requires_confirmation(self) -> bool:
        """Whether this tool requires user confirmation before execution."""
        return True
    
    @property
    def risk_level(self) -> str:
        """Risk level: SAFE, MODERATE, or CRITICAL."""
        return "MODERATE"
    
    @abstractmethod
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        """Execute the tool with given parameters."""
        pass
    
    def validate_params(self, params: Dict[str, Any]) -> tuple[bool, str]:
        """Validate parameters before execution. Returns (is_valid, error_message)."""
        return True, ""


class ClipboardTool(BaseTool):
    """Tool for clipboard operations."""
    
    @property
    def name(self) -> str:
        return "clipboard"
    
    @property
    def description(self) -> str:
        return "Copy text to or read text from the system clipboard"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        action = params.get("action", "read")
        
        try:
            import pyperclip
        except ImportError:
            return ToolResult(
                success=False,
                output="",
                error="pyperclip not installed. Run: pip install pyperclip"
            )
        
        try:
            if action == "write":
                text = params.get("text", "")
                pyperclip.copy(text)
                return ToolResult(success=True, output=f"Copied {len(text)} characters to clipboard")
            else:  # read
                content = pyperclip.paste()
                return ToolResult(success=True, output=content, metadata={"length": len(content)})
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))


class URLOpenerTool(BaseTool):
    """Tool for opening URLs in the default browser."""
    
    @property
    def name(self) -> str:
        return "open_url"
    
    @property
    def description(self) -> str:
        return "Open a URL in the default web browser"
    
    @property
    def requires_confirmation(self) -> bool:
        return True
    
    @property
    def risk_level(self) -> str:
        return "MODERATE"
    
    def validate_params(self, params: Dict[str, Any]) -> tuple[bool, str]:
        url = params.get("url", "")
        if not url:
            return False, "URL is required"
        if not url.startswith(("http://", "https://", "file://")):
            return False, "URL must start with http://, https://, or file://"
        return True, ""
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        url = params.get("url", "")
        
        valid, error = self.validate_params(params)
        if not valid:
            return ToolResult(success=False, output="", error=error)
        
        try:
            webbrowser.open(url)
            return ToolResult(success=True, output=f"Opened URL: {url}")
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))


class ScreenshotTool(BaseTool):
    """Tool for capturing screenshots."""
    
    @property
    def name(self) -> str:
        return "screenshot"
    
    @property
    def description(self) -> str:
        return "Capture a screenshot and save it to the sandbox"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        try:
            from PIL import ImageGrab
        except ImportError:
            return ToolResult(
                success=False,
                output="",
                error="Pillow not installed. Run: pip install Pillow"
            )
        
        try:
            # Generate filename with timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = params.get("filename", f"screenshot_{timestamp}.png")
            
            # Ensure it goes to sandbox
            sandbox_path = os.path.join(os.getcwd(), "Sentinel_Sandbox", filename)
            os.makedirs(os.path.dirname(sandbox_path), exist_ok=True)
            
            # Capture and save
            screenshot = ImageGrab.grab()
            screenshot.save(sandbox_path)
            
            return ToolResult(
                success=True,
                output=f"Screenshot saved to: {sandbox_path}",
                metadata={"path": sandbox_path, "size": screenshot.size}
            )
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))


class EnvironmentTool(BaseTool):
    """Tool for environment variable operations."""
    
    @property
    def name(self) -> str:
        return "environment"
    
    @property
    def description(self) -> str:
        return "Read environment variables (read-only for security)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        action = params.get("action", "get")
        var_name = params.get("name", "")
        
        # Security: Block sensitive env vars
        blocked_patterns = ["API_KEY", "SECRET", "PASSWORD", "TOKEN", "CREDENTIAL"]
        
        if action == "get":
            if not var_name:
                return ToolResult(success=False, output="", error="Variable name required")
            
            # Check for sensitive vars
            for pattern in blocked_patterns:
                if pattern.lower() in var_name.lower():
                    return ToolResult(
                        success=False,
                        output="",
                        error=f"Access to sensitive variable '{var_name}' is blocked"
                    )
            
            value = os.environ.get(var_name, "")
            if value:
                return ToolResult(success=True, output=value)
            else:
                return ToolResult(success=True, output=f"Variable '{var_name}' not found or empty")
        
        elif action == "list":
            # List non-sensitive env vars
            safe_vars = {}
            for key, value in os.environ.items():
                is_sensitive = any(pattern.lower() in key.lower() for pattern in blocked_patterns)
                if not is_sensitive:
                    safe_vars[key] = value[:50] + "..." if len(value) > 50 else value
            
            output_lines = [f"{k}={v}" for k, v in sorted(safe_vars.items())[:20]]
            return ToolResult(
                success=True,
                output="\n".join(output_lines),
                metadata={"total": len(safe_vars), "shown": len(output_lines)}
            )
        
        return ToolResult(success=False, output="", error=f"Unknown action: {action}")


class ToolRegistry:
    """
    Central registry for all available tools.
    Allows dynamic registration and discovery of tools.
    """
    
    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
        self._register_builtin_tools()
    
    def _register_builtin_tools(self):
        """Register the built-in tools."""
        builtin_tools = [
            ClipboardTool(),
            URLOpenerTool(),
            ScreenshotTool(),
            EnvironmentTool(),
        ]
        for tool in builtin_tools:
            self.register(tool)
    
    def register(self, tool: BaseTool) -> None:
        """Register a new tool."""
        self._tools[tool.name] = tool
    
    def unregister(self, name: str) -> bool:
        """Unregister a tool by name."""
        if name in self._tools:
            del self._tools[name]
            return True
        return False
    
    def get(self, name: str) -> Optional[BaseTool]:
        """Get a tool by name."""
        return self._tools.get(name)
    
    def list_tools(self) -> List[Dict[str, Any]]:
        """List all registered tools with their metadata."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "requires_confirmation": tool.requires_confirmation,
                "risk_level": tool.risk_level
            }
            for tool in self._tools.values()
        ]
    
    def execute(self, name: str, params: Dict[str, Any], 
                output_callback: Optional[Callable] = None) -> ToolResult:
        """Execute a tool by name with given parameters."""
        tool = self.get(name)
        if not tool:
            return ToolResult(success=False, output="", error=f"Tool '{name}' not found")
        
        # Validate parameters
        valid, error = tool.validate_params(params)
        if not valid:
            return ToolResult(success=False, output="", error=error)
        
        return tool.execute(params, output_callback)


# Global registry instance
tool_registry = ToolRegistry()
