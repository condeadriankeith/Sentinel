"""
Tool Registry System for Project Sentinel
Provides a modular, extensible architecture for adding new tools.
"""
import os
import subprocess
import webbrowser
from typing import Dict, Any, Callable, Optional, List
from datetime import datetime
from tool_models import BaseTool, ToolResult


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


class WindowsAutomationTool(BaseTool):
    """Tool for Windows UI automation using accessibility controls."""
    
    @property
    def name(self) -> str:
        return "windows_automation"
    
    @property
    def description(self) -> str:
        return "Interact with Windows UI elements using accessibility controls. Parameters: action (list_elements, click, type_text, get_info, find_element, wait_for_element), window_title (optional), element_name (optional), text (optional), timeout (optional)"
    
    @property
    def requires_confirmation(self) -> bool:
        return True
    
    @property
    def risk_level(self) -> str:
        return "MODERATE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        try:
            from pywinauto import Desktop, Application
        except ImportError:
            return ToolResult(
                success=False,
                output="",
                error="pywinauto not installed. Run: pip install pywinauto"
            )
        
        action = params.get("action", "list_elements")
        window_title = params.get("window_title")
        
        try:
            if action == "list_elements":
                if window_title:
                    # Find window by title (regex)
                    try:
                        app = Desktop(backend="uia").window(title_re=window_title, found_index=0)
                        if not app.exists():
                            return ToolResult(success=False, output="", error=f"Window '{window_title}' not found")
                        
                        elements = app.descendants()
                        result = [f"Elements in '{window_title}':"]
                        for el in elements[:100]: # Show more for context
                            try:
                                name = el.element_info.name or "Unnamed"
                                ctype = el.element_info.control_type or "Unknown"
                                result.append(f" - {name} [{ctype}]")
                            except:
                                continue
                        return ToolResult(success=True, output="\n".join(result), metadata={"count": len(elements)})
                    except Exception as e:
                        return ToolResult(success=False, output="", error=f"Error accessing window: {str(e)}")
                else:
                    windows = Desktop(backend="uia").windows()
                    result = ["Visible Windows:"]
                    for w in windows:
                        try:
                            if w.is_visible() and w.window_text():
                                result.append(f" - {w.window_text()}")
                        except:
                            continue
                    return ToolResult(success=True, output="\n".join(result))
            
            elif action == "click":
                element_name = params.get("element_name")
                if not window_title or not element_name:
                    return ToolResult(success=False, output="", error="window_title and element_name are required")
                
                app = Desktop(backend="uia").window(title_re=window_title, found_index=0)
                element = app.child_window(title=element_name, found_index=0)
                element.click_input()
                return ToolResult(success=True, output=f"Clicked element '{element_name}' in '{window_title}'")
            
            elif action == "type_text":
                element_name = params.get("element_name")
                text = params.get("text", "")
                if not window_title or not element_name:
                    return ToolResult(success=False, output="", error="window_title and element_name are required")
                
                app = Desktop(backend="uia").window(title_re=window_title, found_index=0)
                element = app.child_window(title=element_name, found_index=0)
                element.type_keys(text, with_spaces=True)
                return ToolResult(success=True, output=f"Typed text into '{element_name}' in '{window_title}'")
            
            elif action == "get_info":
                if not window_title:
                    return ToolResult(success=False, output="", error="window_title is required")
                
                app = Desktop(backend="uia").window(title_re=window_title, found_index=0)
                info = {
                    "title": app.window_text(),
                    "class": app.class_name(),
                    "rectangle": str(app.rectangle()),
                    "is_visible": app.is_visible(),
                    "is_enabled": app.is_enabled()
                }
                return ToolResult(success=True, output=str(info), metadata=info)
            
            elif action == "find_element":
                element_name = params.get("element_name")
                if not window_title or not element_name:
                    return ToolResult(success=False, output="", error="window_title and element_name are required")
                
                app = Desktop(backend="uia").window(title_re=window_title, found_index=0)
                # Search for element by name or partial name
                elements = app.descendants()
                matches = []
                for el in elements:
                    try:
                        name = el.element_info.name
                        if name and element_name.lower() in name.lower():
                            matches.append({
                                "name": name,
                                "control_type": el.element_info.control_type,
                                "rectangle": str(el.rectangle())
                            })
                    except:
                        continue
                
                if matches:
                    return ToolResult(success=True, output=f"Found {len(matches)} matching elements:\n" + "\n".join([f" - {m['name']} [{m['control_type']}]" for m in matches[:10]]), metadata={"matches": matches})
                else:
                    return ToolResult(success=False, output="", error=f"No element matching '{element_name}' found in '{window_title}'")
            
            elif action == "get_element_at_mouse":
                import pyautogui
                x, y = pyautogui.position()
                el = Desktop(backend="uia").from_point(x, y)
                if el:
                    return ToolResult(success=True, output=f"Element at ({x}, {y}): {el.element_info.name} [{el.element_info.control_type}]", metadata={"name": el.element_info.name, "type": el.element_info.control_type})
                else:
                    return ToolResult(success=False, output="", error="No element found at current mouse position")
            
            elif action == "wait_for_element":
                element_name = params.get("element_name")
                timeout = float(params.get("timeout", 10))
                if not window_title or not element_name:
                    return ToolResult(success=False, output="", error="window_title and element_name are required")
                
                import time
                start_time = time.time()
                while time.time() - start_time < timeout:
                    try:
                        app = Desktop(backend="uia").window(title_re=window_title, found_index=0)
                        if app.exists():
                            element = app.child_window(title=element_name, found_index=0)
                            if element.exists():
                                return ToolResult(success=True, output=f"Element '{element_name}' found in '{window_title}'")
                    except:
                        pass
                    time.sleep(0.5)
                
                return ToolResult(success=False, output="", error=f"Timeout waiting for element '{element_name}' in '{window_title}'")
                
            return ToolResult(success=False, output="", error=f"Unknown action: {action}")
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))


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
        from free_apis import (
            WebSearchTool, WikipediaTool, WeatherTool, 
            WebScraperTool, CurrencyConverterTool,
            TranslationTool, StockTool, DocumentGeneratorTool,
            NewsTool, QRCodeTool, LanguageDetectionTool,
            PDFReaderTool, DataPlotTool, YouTubeTool, FakeDataTool
        )
        builtin_tools = [
            ClipboardTool(),
            URLOpenerTool(),
            ScreenshotTool(),
            EnvironmentTool(),
            WebSearchTool(),
            WikipediaTool(),
            WeatherTool(),
            WebScraperTool(),
            CurrencyConverterTool(),
            TranslationTool(),
            StockTool(),
            DocumentGeneratorTool(),
            NewsTool(),
            QRCodeTool(),
            LanguageDetectionTool(),
            PDFReaderTool(),
            DataPlotTool(),
            YouTubeTool(),
            FakeDataTool(),
            WindowsAutomationTool(),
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
