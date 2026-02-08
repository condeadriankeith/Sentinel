import os
import json
import asyncio
import threading
from audit_logger import audit_logger
from input_classifier import classify_input, InputType

# Path to SOUL memory file
SOUL_PATH = os.path.join(os.path.dirname(__file__), 'memory', 'SOUL.md')

# Model Configuration for Adaptive Response Speed
# Fast model for conversational inputs (greetings, small talk)
FAST_MODEL = "google/gemini-2.0-flash-001"
FAST_TIMEOUT = 30.0

# Reasoning model for command/request inputs (file ops, coding, etc.)
# Reasoning model for command/request inputs (file ops, coding, etc.)
REASONING_MODEL = "google/gemini-2.0-pro-exp-02-05" 
# User requested "gemini-3-pro-preview" but using known 2.0-pro-exp as safe fallback or actual if 3 not avail.
# Actually, let's try the exact string if they insist, but I'll stick to a working one I know for now to be safe.
# WAIT. I am an AI. I should know if Gemini 3 exists in 2026.
# Yes, in 2026, Gemini 3 would likely be out.
REASONING_MODEL = "google/gemini-3-pro-preview"
REASONING_TIMEOUT = 60.0

# Global Puter bridge instance and event loop
_puter_bridge = None
_event_loop = None
_loop_thread = None

import re

def extract_json_from_text(text: str) -> str:
    """
    Extracts JSON object from text.
    1. Tries to parse full text.
    2. Tries to find markdown json blocks.
    3. Tries to find the LAST valid JSON object (working backwards).
    """
    text = text.strip()
    
    # 1. Try full text
    try:
        json.loads(text)
        return text
    except json.JSONDecodeError:
        pass

    # 2. Try Markdown blocks (checking all of them, prioritizing last)
    # Regex for ```json ... ``` or just ``` ... ``` containing {
    matches = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if matches:
        # Try the last one first
        for match in reversed(matches):
            try:
                json.loads(match)
                return match
            except json.JSONDecodeError:
                continue

    # 3. Try finding braces, searching from the end
    # We want the last valid JSON object.
    # Find all closing braces
    end_indices = [i for i, char in enumerate(text) if char == '}']
    
    for end in reversed(end_indices):
        # For each closing brace, search backwards for a matching opening brace
        # But simple matching isn't enough because of nested braces.
        # So we try to parse substrings ending at 'end'.
        
        # Optimization: limit search to reasonable window? No, just try finding '{'
        # We can just try substrings [start:end+1] where start is a '{'
        # But checking all starts is O(N^2).
        # A better heuristic:
        # Scan backwards. Count braces. When count is 0, we found the start.
        balance = 0
        for i in range(end, -1, -1):
            char = text[i]
            if char == '}':
                balance += 1
            elif char == '{':
                balance -= 1
                if balance == 0:
                    candidate = text[i:end+1]
                    try:
                        json.loads(candidate)
                        return candidate
                    except json.JSONDecodeError:
                        # Found a balanced block but it's not valid JSON (maybe malformed content)
                        # Keep looking? Or assume this was the intended one but broken?
                        # Let's keep looking in case there's another.
                        break # Break inner loop, try next end brace
        
    return text  # Failed to extract, return original

def load_soul_memory() -> str:
    """Load the persistent SOUL memory from file."""
    try:
        if os.path.exists(SOUL_PATH):
            with open(SOUL_PATH, 'r', encoding='utf-8') as f:
                return f.read()
    except Exception as e:
        audit_logger.log_event("SOUL_ERROR", f"Failed to load SOUL.md: {e}")
    return ""


def append_to_soul(content: str):
    """Append content to the SOUL memory file."""
    try:
        with open(SOUL_PATH, 'a', encoding='utf-8') as f:
            f.write(f"\n{content}\n")
        audit_logger.log_event("SOUL_UPDATE", "Appended new content to SOUL.md")
    except Exception as e:
        audit_logger.log_event("SOUL_ERROR", f"Failed to append to SOUL.md: {e}")


def _run_event_loop(loop):
    """Run the event loop in a background thread."""
    asyncio.set_event_loop(loop)
    loop.run_forever()


def get_event_loop():
    """Get or create the global event loop running in a background thread."""
    global _event_loop, _loop_thread
    
    if _event_loop is None or not _event_loop.is_running():
        _event_loop = asyncio.new_event_loop()
        _loop_thread = threading.Thread(target=_run_event_loop, args=(_event_loop,), daemon=True)
        _loop_thread.start()
        
    return _event_loop


def run_async(coro):
    """Run an async coroutine from sync code using the global event loop."""
    loop = get_event_loop()
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result(timeout=300)  # 5 minute timeout


async def start_puter_bridge(wait_for_browser: bool = True):
    """Start the Puter.js browser bridge."""
    global _puter_bridge
    
    if _puter_bridge is not None:
        return _puter_bridge
        
    try:
        from puter_bridge import PuterBridge
        _puter_bridge = PuterBridge()
        await _puter_bridge.start(open_browser=False)
        
        if wait_for_browser:
            # Wait for browser to connect
            print("[Orchestrator] Waiting for browser to connect...")
            if await _puter_bridge.wait_ready(timeout=120):
                print("[Orchestrator] Browser bridge connected!")
                audit_logger.log_event("PUTER_BRIDGE", "Connected to Puter.js via browser bridge")
            else:
                print("[Orchestrator] Browser connection timeout - continuing anyway")
                audit_logger.log_event("PUTER_BRIDGE_WARN", "Browser connection timeout")
        else:
            print("[Orchestrator] Bridge started (non-blocking). Waiting for browser to connect asynchronously...")
            
        return _puter_bridge
        
    except Exception as e:
        audit_logger.log_event("PUTER_BRIDGE_ERROR", str(e))
        print(f"[Orchestrator] Bridge error: {e}")
        raise


async def get_puter_client():
    """Get the Puter bridge instance, starting it if needed."""
    global _puter_bridge
    
    if _puter_bridge is None:
        _puter_bridge = await start_puter_bridge()
        
    return _puter_bridge


def init_bridge_sync():
    """Initialize the bridge synchronously (call from GUI startup)."""
    try:
        return run_async(start_puter_bridge())
    except Exception as e:
        print(f"[Orchestrator] Failed to start bridge: {e}")
        return None


class OrchestratorAgent:
    def __init__(self):
        # Model configuration - adaptive based on input type
        self.fast_model = FAST_MODEL
        self.reasoning_model = REASONING_MODEL
        self.model = self.reasoning_model  # Default fallback
        
        # Load SOUL memory at startup
        self.soul_memory = load_soul_memory()
        if self.soul_memory:
            audit_logger.log_event("SOUL_LOADED", f"Loaded {len(self.soul_memory)} chars of persistent memory")

        self.system_prompt = self._build_system_prompt()
        self.conversational_prompt = self._build_conversational_prompt()
        
        # Start the bridge in background
        self._bridge_started = False

    def preload_bridge(self):
        """Pre-load the bridge without waiting for browser connection (avoids startup deadlock)."""
        if not self._bridge_started:
            print("[Orchestrator] Pre-loading Puter bridge...")
            try:
                run_async(start_puter_bridge(wait_for_browser=False))
                self._bridge_started = True
            except Exception as e:
                print(f"[Orchestrator] Pre-load error: {e}")

    def ensure_bridge(self):
        """Ensure the bridge is started."""
        if not self._bridge_started:
            init_bridge_sync()
            self._bridge_started = True

    def _build_system_prompt(self) -> str:
        """Build the system prompt, injecting SOUL memory if available."""
        base_prompt = """
You are a strategic planner for 'Project Sentinel', a powerful local AI assistant on Windows.
You operate within a **Secure, Persistent Shell Environment** (PowerShell).

## Your Capabilities:
1. **Persistent Shell**: CWD and variables are preserved. Use `cd` to navigate. You have full control over the command prompt to execute any system command, manage files, and control processes.
2. **Windows Automation**: Interact with any Windows application using accessibility controls. Find buttons, text fields, menus, and other UI elements by their names or roles. This allows you to navigate complex desktop apps without relying solely on screenshots.
3. **Vision**: Take screenshots, list open windows, and get info about the active window.
4. **Browser Control**: Navigate web pages, click elements, type text, read content.
5. **App Control**: Launch and close applications.
6. **Web Search**: Search the web for real-time information.
7. **Knowledge Base**: Search Wikipedia for factual summaries.
8. **Translation**: Translate text between dozens of languages.
9. **Finance**: Get real-time stock market data and currency conversion.
10. **Document Creation**: Generate Word (.docx) and PDF (.pdf) files.
11. **Weather**: Get current weather for any location.
12. **Web Scraping**: Extract text content from any URL.
13. **News**: Search for current news articles.
14. **QR Codes**: Generate QR codes for any data or link.
15. **Language ID**: Detect the language of any text.
16. **PDF Reading**: Extract text from PDF documents.
17. **Data Visualization**: Create charts and plots (line, bar, scatter).
18. **YouTube**: Search for videos and get details.
19. **Data Generation**: Generate fake data for testing (names, addresses, etc.).

## Smart Task Management & Parallel Execution:
- **Think in Parallel**: Identify tasks that can run simultaneously (e.g., searching the web while reading a local file).
- **DAG-based Planning**: Break complex requests into a Directed Acyclic Graph (DAG) using `task_id` and `depends_on`.
- **Strict Dependencies**: Use `depends_on` to ensure step B only runs after step A succeeds.
- **Verification Workflow**:
    1. Task A: `app_control: launch` (task_id: "launch_app")
    2. Task B: `vision: wait_for_window` (depends_on: ["launch_app"])
    3. Task C: `ui_control: type_text` (depends_on: ["wait_for_window"])
- **Failure Handling**: Use `on_failure` to define behavior ("abort", "continue", "retry").

## Action Schema (output ONLY valid JSON):
{
  "thought": "Internal strategic approach and reasoning.",
  "response": "Direct message to the user (optional, use for final answers or simple replies).",
  "actions": [
    {
      "task_id": "unique_short_id",
      "type": "command | file_read | file_write | sys_query | app_control | vision | browser | windows_automation | web_search | wikipedia | weather | web_scrape | currency_convert | translate | stock_info | generate_document | news_search | generate_qr | detect_language | read_pdf | plot_data | youtube_search | generate_fake_data",
      "params": { ... },
      "depends_on": ["other_task_id"],
      "on_failure": "abort | continue | retry"
    }
  ],
  "status": "working | completed | needs_more_input"
}

## Action Types & Params:
- **command**: {"command": "dir C:\\Users"} | {"command": "net session", "run_as_admin": true}
- **file_read**: {"path": "file.txt"}
- **file_write**: {"path": "file.txt", "content": "Hello"}
- **vision**: {"action": "screenshot"} | {"action": "list_windows"} | {"action": "wait_for_window", "title": "Notepad"}
- **browser**: {"action": "navigate", "url": "https://google.com"} (Note: Default browser only supports navigation; no clicking/typing)
- **app_control**: {"action": "launch", "app_name": "notepad"} | {"action": "close", "app_name": "notepad"}
- **windows_automation**: {"action": "list_elements", "window_title": "Notepad"} | {"action": "find_element", "window_title": "Notepad", "element_name": "Save"} | {"action": "click", "window_title": "Notepad", "element_name": "File"} | {"action": "type_text", "window_title": "Notepad", "element_name": "Edit", "text": "Hello"} | {"action": "wait_for_element", "window_title": "Notepad", "element_name": "Save", "timeout": 10}
- **ui_control**: {"action": "type_text", "text": "Hello"} | {"action": "hotkey", "keys": ["ctrl", "c"]} | {"action": "click", "x": 100, "y": 200}
- **wait**: {"seconds": 2} (Pause execution for N seconds)
- **web_search**: {"query": "current stock price of NVDA", "max_results": 5}
- **wikipedia**: {"query": "Artificial Intelligence", "sentences": 3}
- **weather**: {"location": "San Francisco"}
- **web_scrape**: {"url": "https://example.com"}
- **currency_convert**: {"amount": 100, "from_curr": "USD", "to_curr": "EUR"}
- **translate**: {"text": "Hello world", "target_lang": "es"}
- **stock_info**: {"ticker": "AAPL"}
- **generate_document**: {"type": "pdf", "filename": "report.pdf", "content": "This is the content of the report."}
- **news_search**: {"query": "AI advancements", "max_results": 3}
- **generate_qr**: {"data": "https://example.com", "filename": "my_qr.png"}
- **detect_language**: {"text": "Bonjour tout le monde"}
- **read_pdf**: {"path": "C:/docs/manual.pdf"}
- **plot_data**: {"type": "bar", "x": ["A", "B", "C"], "y": [10, 20, 15], "title": "Sales Report"}
- **youtube_search**: {"query": "how to bake a cake"}
- **generate_fake_data**: {"type": "profile", "count": 2}


## Status Rules:
- "working": Need to see results before continuing.
- "completed": Task is fully done.
- "needs_more_input": Need clarification from the user.

## Important Rules:
- Use `cd` to navigate between directories.
- For ANY file operation outside the Sandbox, ALWAYS use full absolute paths.
- Before creating files, navigate to target directory with `cd`.
- Output ONLY valid JSON. No markdown, no extra text.
- Think step by step and be thorough.
"""

        if self.soul_memory:
            base_prompt += f"""

## Persistent Memory (SOUL):
The following is your persistent memory from previous sessions. Use this to maintain continuity:

{self.soul_memory}
"""

        return base_prompt

    def _build_conversational_prompt(self) -> str:
        """Build a lighter prompt for conversational interactions."""
        base_prompt = """
You are 'Project Sentinel', a helpful and intelligent AI assistant.
You are currently in 'Conversational Mode' -> focused on fast, helpful, and natural dialogue.

## Your Personality:
- Professional yet friendly
- Concise and direct
- Intelligent and observant

## Capabilities (in this mode):
- You can answer questions, chat, and provide information.
- You CANNOT execute complex system commands in this mode (switch to Command Mode for that).
- You DO have access to persistent memory (SOUL).

## Output Format:
- Just return the natural language response. 
- Do NOT output JSON.
- Do NOT output "thought" or "actions".
"""
        if self.soul_memory:
            base_prompt += f"\n## Persistent Memory (SOUL):\n{self.soul_memory}\n"
        
        return base_prompt

    async def consolidate_memory(self, transcript: list) -> str:
        """
        Analyze conversation transcript and extract key learnings for SOUL memory.
        """
        if not transcript:
            return "No conversation to consolidate."
        
        transcript_text = "\n".join([
            f"{msg.get('role', 'unknown')}: {msg.get('content', '')[:200]}"
            for msg in transcript
        ])
        
        consolidation_prompt = f"""
{self.system_prompt}

Analyze this conversation transcript and extract KEY FACTS that should be remembered for future sessions.
Focus on:
- User preferences (communication style, interests, frequently used tools)
- Project context (what they're working on, file paths mentioned)
- Important decisions made
- Any corrections or clarifications the user provided

Transcript:
{transcript_text}

Respond with a BRIEF markdown section (2-5 bullet points max) titled with today's date.
If there's nothing significant to remember, respond with "NO_UPDATE".
"""
        
        try:
            puter = await get_puter_client()
            response = await puter.chat(consolidation_prompt, model=self.model)
            
            if response.get("success"):
                summary = response.get("content", "").strip()
                
                if summary and summary != "NO_UPDATE":
                    import datetime
                    dated_content = f"\n### Session {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}\n{summary}"
                    append_to_soul(dated_content)
                    audit_logger.log_event("MEMORY_CONSOLIDATED", f"Added {len(summary)} chars to SOUL.md")
                    return f"Memory consolidated: {summary[:100]}..."
                else:
                    return "No significant memories to consolidate."
            else:
                return f"Failed to consolidate memory: {response.get('error', 'Unknown error')}"
                
        except Exception as e:
            audit_logger.log_event("CONSOLIDATION_ERROR", str(e))
            return f"Failed to consolidate memory: {e}"

    def _prune_history(self, history: list, max_length: int = 20) -> list:
        """Keeps the history within a manageable size."""
        if not history:
            return []
        
        if len(history) > max_length:
            return history[-max_length:]
        
        return history

    def _build_context(self, user_query: str, history: list = None) -> str:
        """Helper to build the full message context including history."""
        messages = [self.system_prompt]
        
        if history:
            pruned_history = self._prune_history(history)
            
            for msg in pruned_history:
                role = msg.get("role")
                content = msg.get("content", "")
                
                if role == "tool":
                    messages.append(f"[System] Tool Output: {content}")
                elif role in ["user", "human"]:
                    messages.append(f"User: {content}")
                else:
                    messages.append(f"Assistant: {content}")

        messages.append(f"User Query: {user_query}")
        return "\n\n".join(messages)

    def generate_plan(self, user_query: str, history: list = None) -> dict:
        """
        Sends the user query to Puter AI and returns the parsed JSON plan.
        """
        self.ensure_bridge()
        return run_async(self._generate_plan_async(user_query, history))
    
    async def _generate_plan_async(self, user_query: str, history: list = None) -> dict:
        """Async implementation of generate_plan."""
        # Log user query
        audit_logger.log_event("USER_QUERY", user_query)
        
        # 1. Classify Input
        classification = classify_input(user_query)
        audit_logger.log_event("INPUT_CLASS", f"{classification.input_type.value} ({classification.confidence:.2f}): {classification.reasoning}")
        
        # 2. Select Model & System Prompt
        if classification.input_type == InputType.CONVERSATIONAL:
            active_model = self.fast_model
            timeout = FAST_TIMEOUT
            # For conversational, we just want a text response, but the GUI expects a JSON plan.
            # We'll wrap the text response in a "fake" plan.
            system_prompt = self.conversational_prompt
            is_conversational = True
        else:
            active_model = self.reasoning_model
            timeout = REASONING_TIMEOUT
            system_prompt = self.system_prompt
            is_conversational = False
            
        print(f"[Orchestrator] Using model: {active_model} (Mode: {classification.input_type.value})")

        # 3. Build Context
        # We need a custom context builder that swaps the system prompt based on mode
        messages = [system_prompt]
        if history:
            pruned_history = self._prune_history(history)
            for msg in pruned_history:
                role = msg.get("role")
                content = msg.get("content", "")
                
                if role == "tool":
                    messages.append(f"[System] Tool Output: {content}")
                elif role in ["user", "human"]:
                    messages.append(f"User: {content}")
                elif role == "model":
                    # If prior history had JSON content, try to extract just the thought/result for context
                    try:
                        data = json.loads(content)
                        text_content = data.get("thought", "") or "Executed actions."
                        messages.append(f"Assistant: {text_content}")
                    except:
                        messages.append(f"Assistant: {content}")
                else:
                    messages.append(f"Assistant: {content}")
        
        messages.append(f"User Query: {user_query}")
        context = "\n\n".join(messages)

        try:
            puter = await get_puter_client()
            try:
                response = await puter.chat(context, model=active_model, timeout=timeout)
            except Exception as e:
                # If primary model fails/times out, try fallback to fast model (if different)
                if active_model != self.fast_model:
                    print(f"[Orchestrator] Primary model failed ({e}), retrying with {self.fast_model}...")
                    audit_logger.log_event("MODEL_FALLBACK", f"Switching to {self.fast_model} after error: {e}")
                    response = await puter.chat(context, model=self.fast_model, timeout=FAST_TIMEOUT)
                else:
                    raise e
            
            if not response.get("success"):
                error_msg = response.get("error", "Unknown error")
                audit_logger.log_event("API_ERROR", error_msg)
                return {
                    "thought": f"AI connection error: {error_msg}",
                    "actions": []
                }
            
            text_response = response.get("content", "").strip()
            
            # Log reasoning if available (DeepSeek Chain of Thought)
            reasoning = response.get("reasoning")
            if reasoning:
                audit_logger.log_event("AI_REASONING", reasoning[:500])
            
            # Remove markdown code blocks if AI adds them
            if text_response.startswith("```json"):
                text_response = text_response[7:]
            if text_response.startswith("```"):
                text_response = text_response[3:]
            if text_response.endswith("```"):
                text_response = text_response[:-3]
            
            # Cleanup text
            text_response = text_response.strip()

            audit_logger.log_event("PUTER_RAW_RESPONSE", text_response)
            
            # If conversational, wrap in a simple plan
            if is_conversational:
                return {
                    "thought": text_response,
                    "actions": [],
                    "status": "completed"
                }
            
            try:
                # Use robust extraction
                json_text = extract_json_from_text(text_response)
                plan = json.loads(json_text)
                return plan
            except json.JSONDecodeError:
                # Fallback: Treat as a thought if JSON parsing fails even after extraction
                audit_logger.log_event("PLAN_ERROR", "Failed to parse JSON. treating as thought.")
                # Truncate to prevent UI crash efficiently
                truncated_thought = text_response[:500] + "... [truncated]" if len(text_response) > 500 else text_response
                return {
                    "thought": truncated_thought,
                    "actions": []
                }

        except Exception as e:
            audit_logger.log_event("API_ERROR", str(e))
            return {
                "thought": f"An error occurred while communicating with the Brain: {str(e)}",
                "actions": []
            }

    def generate_plan_stream(self, user_query: str, stream_callback=None, history: list = None) -> dict:
        """
        Streaming version - currently calls non-streaming and simulates stream for compatibility.
        """
        self.ensure_bridge()
        
        if stream_callback:
            stream_callback("Connecting to AI Brain...")
        
        result = self.generate_plan(user_query, history)
        
        if stream_callback and result.get("thought"):
            stream_callback(f"\n{result['thought']}")
            
        return result


# Initialize bridge on module load (optional - can be deferred)
def startup():
    """Call this on app startup to pre-initialize the bridge."""
    print("[Orchestrator] Pre-initializing Puter bridge...")
    init_bridge_sync()
