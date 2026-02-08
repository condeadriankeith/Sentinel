"""
Browser Controller for Project Sentinel
Provides web automation capabilities using Playwright.
"""
import os
import asyncio
from typing import Optional, Dict, Any
from audit_logger import audit_logger


class BrowserController:
    """
    Manages a Playwright browser instance for web automation.
    Supports navigation, clicking, typing, and page reading.
    """
    
    def __init__(self):
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._is_initialized = False
    
    async def _ensure_initialized(self):
        """Lazily initialize Playwright and browser."""
        if self._is_initialized:
            return
        
        try:
            from playwright.async_api import async_playwright
            
            self._playwright = await async_playwright().start()
            
            try:
                self._browser = await self._playwright.chromium.launch(
                    headless=False,  # Visible browser for user oversight
                    args=['--start-maximized']
                )
            except Exception as e:
                if "Executable doesn't exist" in str(e):
                    audit_logger.log_event("BROWSER_FIX", "Missing browser detected. Installing Chromium...")
                    print("[Browser] Installing Chromium... (this may take a minute)")
                    
                    # Self-healing: Install dependencies
                    process = await asyncio.create_subprocess_shell(
                        "playwright install chromium",
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE
                    )
                    await process.communicate()
                    
                    print("[Browser] Installation complete. Retrying launch...")
                    self._browser = await self._playwright.chromium.launch(
                        headless=False,
                        args=['--start-maximized']
                    )
                else:
                    raise e

            self._context = await self._browser.new_context(
                viewport={'width': 1920, 'height': 1080}
            )
            self._page = await self._context.new_page()
            self._is_initialized = True
            audit_logger.log_event("BROWSER_INIT", "Browser initialized successfully")
            
        except Exception as e:
            audit_logger.log_event("BROWSER_ERROR", f"Failed to initialize browser: {e}")
            raise
    
    async def navigate(self, url: str) -> str:
        """Navigate to a URL."""
        await self._ensure_initialized()
        
        try:
            await self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            title = await self._page.title()
            audit_logger.log_event("BROWSER_NAVIGATE", f"Navigated to: {url}")
            return f"Navigated to: {url}\nPage Title: {title}"
        except Exception as e:
            return f"Error navigating to {url}: {str(e)}"
    
    async def click(self, selector: str) -> str:
        """Click an element by selector."""
        await self._ensure_initialized()
        
        try:
            await self._page.click(selector, timeout=10000)
            audit_logger.log_event("BROWSER_CLICK", f"Clicked: {selector}")
            return f"Clicked element: {selector}"
        except Exception as e:
            return f"Error clicking {selector}: {str(e)}"
    
    async def type_text(self, selector: str, text: str) -> str:
        """Type text into an input field."""
        await self._ensure_initialized()
        
        try:
            await self._page.fill(selector, text, timeout=10000)
            audit_logger.log_event("BROWSER_TYPE", f"Typed into: {selector}")
            return f"Typed '{text[:20]}...' into {selector}"
        except Exception as e:
            return f"Error typing into {selector}: {str(e)}"
    
    async def get_text(self, selector: str = "body") -> str:
        """Get text content from the page or a specific element."""
        await self._ensure_initialized()
        
        try:
            element = await self._page.query_selector(selector)
            if element:
                text = await element.text_content()
                # Truncate if too long
                if len(text) > 2000:
                    text = text[:2000] + "... [truncated]"
                return text
            return "Element not found"
        except Exception as e:
            return f"Error getting text: {str(e)}"
    
    async def get_page_info(self) -> str:
        """Get current page URL and title."""
        await self._ensure_initialized()
        
        try:
            url = self._page.url
            title = await self._page.title()
            return f"URL: {url}\nTitle: {title}"
        except Exception as e:
            return f"Error getting page info: {str(e)}"
    
    async def screenshot(self, save_path: str = None) -> str:
        """Take a screenshot of the current page."""
        await self._ensure_initialized()
        
        try:
            from datetime import datetime
            
            if not save_path:
                sandbox_dir = os.path.join(os.path.dirname(__file__), "Sentinel_Sandbox")
                os.makedirs(sandbox_dir, exist_ok=True)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                save_path = os.path.join(sandbox_dir, f"browser_screenshot_{timestamp}.png")
            
            await self._page.screenshot(path=save_path, full_page=False)
            audit_logger.log_event("BROWSER_SCREENSHOT", f"Browser screenshot: {save_path}")
            return f"Browser screenshot saved to: {save_path}"
        except Exception as e:
            return f"Error taking screenshot: {str(e)}"
    
    async def execute_script(self, script: str) -> str:
        """Execute JavaScript on the page."""
        await self._ensure_initialized()
        
        try:
            result = await self._page.evaluate(script)
            return f"Script result: {result}"
        except Exception as e:
            return f"Error executing script: {str(e)}"
    
    async def close(self):
        """Close the browser and cleanup."""
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        self._is_initialized = False
        audit_logger.log_event("BROWSER_CLOSE", "Browser closed")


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
