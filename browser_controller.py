"""
Browser Controller for Project Sentinel
Provides web automation capabilities using the system's default browser.
"""
import os
import webbrowser
import time
import asyncio
from typing import Optional, Dict, Any
from audit_logger import audit_logger


class BrowserController:
    """
    Manages interactions with the system's default browser.
    Focuses on opening URLs, as full automation (clicking/typing) 
    requires specific browser drivers.
    """
    
    def __init__(self):
        self._is_initialized = True
    
    async def _ensure_initialized(self):
        """No complex initialization needed for default browser."""
        pass
    
    async def navigate(self, url: str) -> str:
        """Open a URL in the system default browser."""
        try:
            # Add protocol if missing
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
                
            webbrowser.open(url)
            audit_logger.log_event("BROWSER_NAVIGATE", f"Opened in default browser: {url}")
            return f"Opened {url} in your default browser."
        except Exception as e:
            return f"Error opening {url}: {str(e)}"
    
    async def click(self, selector: str) -> str:
        """Clicking via default browser is limited without Playwright."""
        return "Error: Deep automation (clicking/typing) is restricted to Playwright. Default browser only supports navigation."
    
    async def type_text(self, selector: str, text: str) -> str:
        """Typing via default browser is limited without Playwright."""
        return "Error: Deep automation (clicking/typing) is restricted to Playwright. Default browser only supports navigation."
    
    async def get_text(self, selector: str = "body") -> str:
        """Reading text via default browser is limited without Playwright."""
        return "Error: Reading page content is restricted to Playwright. Default browser only supports navigation."
    
    async def get_page_info(self) -> str:
        """Page info via default browser is limited without Playwright."""
        return "Error: Accessing page metadata is restricted to Playwright. Default browser only supports navigation."
    
    async def screenshot(self, save_path: str = None) -> str:
        """Taking browser-specific screenshots is limited without Playwright."""
        return "Error: Browser-specific screenshots are restricted to Playwright. Use 'vision: screenshot' for a full screen capture."
    
    async def execute_script(self, script: str) -> str:
        """Executing scripts via default browser is limited without Playwright."""
        return "Error: Script execution is restricted to Playwright. Default browser only supports navigation."
    
    async def close(self):
        """Closing the default browser via script is generally not supported across OSs."""
        return "Note: Closing the default browser is not supported for safety and compatibility reasons."


class BrowserToolkit:
    """
    Synchronous wrapper around BrowserController for use in Toolkit.
    Manages its own event loop for async operations.
    """
    
    def __init__(self):
        self._controller = BrowserController()
        self._loop = None
    
    def _get_loop(self):
        """Get or create an event loop for this thread."""
        try:
            # interacting with the event loop in a thread where no loop is set throws RuntimeError
            # or returns a loop that might be closed/attached to another thread context in some versions
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = None

            if loop is None or loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            self._loop = loop
        except Exception as e:
            # Fallback
            print(f"[BrowserToolkit] Error getting loop: {e}")
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
        
        return self._loop
    
    def _run_async(self, coro):
        """Run an async coroutine synchronously."""
        loop = self._get_loop()
        return loop.run_until_complete(coro)
    
    def navigate(self, url: str) -> str:
        return self._run_async(self._controller.navigate(url))
    
    def click(self, selector: str) -> str:
        return self._run_async(self._controller.click(selector))
    
    def type_text(self, selector: str, text: str) -> str:
        return self._run_async(self._controller.type_text(selector, text))
    
    def get_text(self, selector: str = "body") -> str:
        return self._run_async(self._controller.get_text(selector))
    
    def get_page_info(self) -> str:
        return self._run_async(self._controller.get_page_info())
    
    def screenshot(self, save_path: str = None) -> str:
        return self._run_async(self._controller.screenshot(save_path))
    
    def close(self):
        self._run_async(self._controller.close())
