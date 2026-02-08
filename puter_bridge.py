"""
Puter.js Bridge Client for Python

This module provides a Python interface to the Puter.js SDK running in a browser.
It uses WebSocket to communicate with the browser-based bridge (puter_bridge.html).

No API keys or credentials required - Puter.js handles auth via browser popup.
"""

import asyncio
import json
import webbrowser
import os
import threading
from typing import Optional, Callable, Any
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
import socket

# WebSocket server for receiving browser connections
try:
    import websockets
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False
    print("[PuterBridge] Warning: websockets not installed. Run: pip install websockets")


class BridgeHTTPHandler(SimpleHTTPRequestHandler):
    """Simple HTTP handler to serve the bridge HTML file."""
    
    def __init__(self, *args, directory=None, **kwargs):
        self.directory = directory
        super().__init__(*args, **kwargs)
    
    def translate_path(self, path):
        """Serve files from the specified directory."""
        if self.directory:
            return os.path.join(self.directory, os.path.basename(path) or 'puter_bridge.html')
        return super().translate_path(path)
    
    def log_message(self, format, *args):
        """Suppress HTTP logging."""
        pass


def find_free_port(start=8080, end=8100):
    """Find a free port in the given range."""
    for port in range(start, end):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('localhost', port))
                return port
        except OSError:
            continue
    return None


class PuterBridge:
    """
    Bridge between Python and Puter.js running in browser.
    
    The browser handles Puter authentication automatically via popup.
    This class manages the WebSocket connection and request/response flow.
    """
    
    def __init__(self, ws_port: int = 8765, http_port: int = None):
        self.ws_port = ws_port
        self.http_port = http_port or find_free_port(8080, 8100)
        self.ws_server = None
        self.http_server = None
        self.http_thread = None
        self.client_ws = None
        self.pending_requests: dict = {}
        self.request_counter = 0
        self.is_ready = asyncio.Event()
        self._running = False
        self._loop = None
        
    def _start_http_server(self):
        """Start HTTP server to serve the bridge HTML."""
        bridge_dir = os.path.dirname(os.path.abspath(__file__))
        
        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=bridge_dir, **kwargs)
            
            def log_message(self, format, *args):
                pass  # Suppress logging
        
        # Try to bind to the assigned port, or find a new one if taken
        retries = 10
        for i in range(retries):
            try:
                self.http_server = HTTPServer(('localhost', self.http_port), Handler)
                self.http_thread = threading.Thread(target=self.http_server.serve_forever, daemon=True)
                self.http_thread.start()
                print(f"[PuterBridge] HTTP server running on http://localhost:{self.http_port}")
                return
            except OSError as e:
                print(f"[PuterBridge] Port {self.http_port} in use, trying next...")
                self.http_port += 1
        
        print(f"[PuterBridge] HTTP Server failed to start after {retries} attempts")
        raise OSError("Could not bind HTTP server port")
        
    async def start(self, open_browser: bool = True):
        """Start the WebSocket server and optionally open the browser bridge."""
        if not WEBSOCKETS_AVAILABLE:
            raise ImportError("websockets library not installed")
            
        if self._running:
            return
            
        self._running = True
        self._loop = asyncio.get_event_loop()
        
        # Start HTTP server to serve static files (required for Puter.js)
        self._start_http_server()
        
        # Start WebSocket server
        # Try to bind to the assigned port, or find a new one if taken
        retries = 10
        for i in range(retries):
            try:
                self.ws_server = await websockets.serve(
                    self._handle_client,
                    "localhost",
                    self.ws_port
                )
                print(f"[PuterBridge] WebSocket server running on ws://localhost:{self.ws_port}")
                break
            except OSError:
                print(f"[PuterBridge] WS Port {self.ws_port} in use, trying next...")
                self.ws_port += 1
        
        if not self.ws_server:
             raise OSError("Could not bind WebSocket server port")
        
        # Open the bridge HTML in default browser (via HTTP, not file://)
        if open_browser:
            bridge_url = f"http://localhost:{self.http_port}/puter_bridge.html"
            print(f"[PuterBridge] Opening browser: {bridge_url}")
            webbrowser.open(bridge_url)
            
        print("[PuterBridge] Waiting for browser connection...")
        
    async def stop(self):
        """Stop the WebSocket and HTTP servers."""
        self._running = False
        if self.ws_server:
            self.ws_server.close()
            await self.ws_server.wait_closed()
        if self.http_server:
            self.http_server.shutdown()
        self.ws_server = None
        self.http_server = None
        self.client_ws = None
        
    async def _handle_client(self, websocket, path=None):
        """Handle incoming WebSocket connections from the browser bridge."""
        self.client_ws = websocket
        print("[PuterBridge] Browser connected!")
        
        try:
            async for message in websocket:
                data = json.loads(message)
                await self._process_message(data)
        except Exception as e:
            print(f"[PuterBridge] Connection error: {e}")
        finally:
            if self.client_ws == websocket:
                self.client_ws = None
                self.is_ready.clear()
                print("[PuterBridge] Browser disconnected")
                
    async def _process_message(self, data: dict):
        """Process messages from the browser bridge."""
        msg_type = data.get("type")
        
        if msg_type == "bridge_ready":
            print("[PuterBridge] Bridge ready - Puter.js authenticated!")
            self.is_ready.set()
            
        elif msg_type == "ai_response":
            request_id = data.get("requestId")
            if request_id in self.pending_requests:
                future = self.pending_requests.pop(request_id)
                if not future.done():
                    future.set_result(data)
                    
        elif msg_type == "pong":
            pass  # Keepalive response
            
    async def wait_ready(self, timeout: float = 120.0):
        """Wait for the browser bridge to connect and authenticate."""
        try:
            await asyncio.wait_for(self.is_ready.wait(), timeout)
            return True
        except asyncio.TimeoutError:
            print("[PuterBridge] Timeout waiting for browser connection")
            return False
            
    async def chat(
        self,
        prompt: str,
        model: str = "deepseek/deepseek-v3.2-speciale",
        stream: bool = True,
        timeout: float = 180.0
    ) -> dict:
        """
        Send a chat request to Puter AI via the browser bridge.
        
        Args:
            prompt: The message to send to the AI
            model: Model to use (default: deepseek/deepseek-v3.2-speciale)
            stream: Whether to stream the response
            timeout: Request timeout in seconds
            
        Returns:
            dict with keys:
                - success: bool
                - content: str (the AI response)
                - reasoning: str or None (chain of thought if available)
                - error: str (if success is False)
        """
        if not self.client_ws:
            return {"success": False, "error": "Browser bridge not connected. Please ensure the browser window is open."}
            
        self.request_counter += 1
        request_id = f"req_{self.request_counter}"
        
        # Create future for response
        future = asyncio.Future()
        self.pending_requests[request_id] = future
        
        # Send request to browser
        request = {
            "type": "ai_request",
            "requestId": request_id,
            "prompt": prompt,
            "options": {
                "model": model,
                "stream": stream
            }
        }
        
        try:
            await self.client_ws.send(json.dumps(request))
            result = await asyncio.wait_for(future, timeout)
            return result
        except asyncio.TimeoutError:
            self.pending_requests.pop(request_id, None)
            return {"success": False, "error": "Request timed out"}
        except Exception as e:
            self.pending_requests.pop(request_id, None)
            return {"success": False, "error": str(e)}


# Global singleton instance
_bridge_instance: Optional[PuterBridge] = None
_bridge_lock = threading.Lock()


async def get_puter_bridge(open_browser: bool = True) -> PuterBridge:
    """Get or create the global PuterBridge instance."""
    global _bridge_instance
    with _bridge_lock:
        if _bridge_instance is None:
            _bridge_instance = PuterBridge()
            await _bridge_instance.start(open_browser=open_browser)
    return _bridge_instance


def get_bridge_sync() -> Optional[PuterBridge]:
    """Get the bridge instance synchronously (returns None if not initialized)."""
    return _bridge_instance


# Simple synchronous wrapper for non-async code
def chat_sync(prompt: str, model: str = "deepseek/deepseek-v3.2-speciale") -> dict:
    """Synchronous wrapper for chat function."""
    async def _run():
        bridge = await get_puter_bridge()
        await bridge.wait_ready(timeout=60)
        return await bridge.chat(prompt, model=model)
    return asyncio.run(_run())


if __name__ == "__main__":
    # Test the bridge
    async def test():
        print("Starting Puter Bridge test...")
        bridge = await get_puter_bridge()
        
        print("Waiting for browser to connect and authenticate...")
        if await bridge.wait_ready(timeout=120):
            print("Bridge ready! Sending test prompt...")
            
            result = await bridge.chat(
                "What is 2 + 2? Answer in one word.",
                model="deepseek/deepseek-v3.2-speciale"
            )
            
            if result.get("success"):
                print(f"\nResponse: {result.get('content')}")
                if result.get("reasoning"):
                    print(f"\nReasoning: {result.get('reasoning')}")
            else:
                print(f"\nError: {result.get('error')}")
        else:
            print("Failed to connect to browser")
            
        input("\nPress Enter to exit...")
        await bridge.stop()
        
    asyncio.run(test())
