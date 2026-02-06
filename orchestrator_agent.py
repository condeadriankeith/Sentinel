import os
import json
import google.generativeai as genai
from dotenv import load_dotenv
from audit_logger import audit_logger

# Load environment variables
load_dotenv()

# Path to SOUL memory file
SOUL_PATH = os.path.join(os.path.dirname(__file__), 'memory', 'SOUL.md')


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


class OrchestratorAgent:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY not found in .env file.")
        
        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel('gemini-3-flash-preview')
        
        # Load SOUL memory at startup
        self.soul_memory = load_soul_memory()
        if self.soul_memory:
            audit_logger.log_event("SOUL_LOADED", f"Loaded {len(self.soul_memory)} chars of persistent memory")

        self.system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        """Build the system prompt, injecting SOUL memory if available."""
        base_prompt = """
You are a strategic planner for 'Project Sentinel', a secure local AI assistant.
You operate within a STRICT SANDBOX environment to protect the user's system.

Your constraints:
1. **File Access**: You can ONLY write or modify files inside the `Sentinel_Sandbox/` directory.
2. **Commands**: You can run standard Windows commands (dir, echo, type) but dangerous system commands (format, net user) are blocked.
3. **Safety First**: Your goal is to be helpful while assuming the user needs protection from accidental data loss.

You MUST output valid JSON matching this exact schema:
{
  "thought": "Reasoning: Why is this step necessary? Why is it safe? (e.g. 'Checking directory exists before writing')",
  "actions": [
    {
      "type": "command | file_read | file_write | sys_query | app_control",
      "params": {"command": "dir Sentinel_Sandbox"} // strict paths!
      "user_confirmation_required": true | false
    }
  ],
  "status": "working | completed | needs_more_input"
}

STATUS RULES:
- "working": You need to see the result of these actions before proceeding.
- "completed": The user's request is fully satisfied.
- "needs_more_input": You cannot proceed without user clarification.

IMPORTANT:
- **Batch Actions**: If you need to run multiple commands (e.g., create dir, then write file), put them ALL in the `actions` list of a single response so the user can review them together.
- **Clear Thoughts**: Your "thought" field is shown to the user in a "Plan Review" dialog. Make it clear and reassuring.
- Do NOT provide markdown blocks (```json). Just raw JSON.
- Always check if `Sentinel_Sandbox` exists before writing to it.
"""
        
        # Inject SOUL memory if available
        if self.soul_memory:
            soul_section = f"""

## PERSISTENT MEMORY (Your Soul)
The following is your persistent memory from past sessions. Use this context to personalize your responses:

{self.soul_memory}

---
"""
            return base_prompt + soul_section
        
        return base_prompt

    def reload_soul(self):
        """Reload SOUL memory from disk (for updates during session)."""
        self.soul_memory = load_soul_memory()
        self.system_prompt = self._build_system_prompt()
        audit_logger.log_event("SOUL_RELOADED", "SOUL memory reloaded")

    def consolidate_memory(self):
        """
        Use the LLM to summarize recent transcript and append key facts to SOUL.md.
        This is the "memory compaction" process.
        """
        # Get recent transcript
        recent = audit_logger.get_recent_transcript(n=30)
        if not recent:
            return "No transcript to consolidate."
        
        # Format transcript for LLM
        transcript_text = "\n".join([
            f"[{e.get('role', 'system')}] ({e.get('event', 'text')}): {e.get('content', '')[:200]}"
            for e in recent
        ])
        
        consolidation_prompt = f"""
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
            response = self.model.generate_content([{"role": "user", "parts": [consolidation_prompt]}])
            summary = response.text.strip()
            
            if summary and summary != "NO_UPDATE":
                import datetime
                dated_content = f"\n### Session {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}\n{summary}"
                append_to_soul(dated_content)
                audit_logger.log_event("MEMORY_CONSOLIDATED", f"Added {len(summary)} chars to SOUL.md")
                return f"Memory consolidated: {summary[:100]}..."
            else:
                return "No significant memories to consolidate."
                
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

    def _build_context(self, user_query: str, history: list = None) -> list:
        """Helper to build the full message context including history."""
        messages = [
            {"role": "user", "parts": [self.system_prompt]}
        ]
        
        if history:
            pruned_history = self._prune_history(history)
            
            for msg in pruned_history:
                role = "user" if msg.get("role") in ["user", "human"] else "model"
                content = msg.get("content", "")
                if content:
                    messages.append({"role": role, "parts": [content]})

        messages.append({"role": "user", "parts": [f"User Query: {user_query}"]})
        return messages

    def generate_plan(self, user_query: str, history: list = None) -> dict:
        """
        Sends the user query to Gemini and returns the parsed JSON plan.
        """
        # Log user query
        audit_logger.log_event("USER_QUERY", user_query)
        
        messages = self._build_context(user_query, history)

        try:
            response = self.model.generate_content(messages)
            text_response = response.text.strip()
            
            # Remove markdown code blocks if Gemini adds them
            if text_response.startswith("```json"):
                text_response = text_response[7:]
            if text_response.endswith("```"):
                text_response = text_response[:-3]
            
            text_response = text_response.strip()

            audit_logger.log_event("GEMINI_RAW_RESPONSE", text_response)
            
            try:
                plan = json.loads(text_response)
                return plan
            except json.JSONDecodeError:
                audit_logger.log_event("PLAN_ERROR", "Failed to parse JSON from Gemini.")
                return {
                    "thought": "Failed to parse valid JSON from the AI. The response was not in the expected format.",
                    "actions": []
                }

        except Exception as e:
            audit_logger.log_event("API_ERROR", str(e))
            return {
                "thought": f"An error occurred while communicating with the Brain: {str(e)}",
                "actions": []
            }

    def generate_plan_stream(self, user_query: str, stream_callback, history: list = None) -> dict:
        """
        Sends the user query to Gemini and returns the parsed JSON plan,
        while streaming the raw text response to the callback.
        """
        # Log user query
        audit_logger.log_event("USER_QUERY", user_query)
        
        messages = self._build_context(user_query, history)

        try:
            response = self.model.generate_content(messages, stream=True)
            full_text = ""
            
            for chunk in response:
                text_chunk = chunk.text
                full_text += text_chunk
                if stream_callback:
                    stream_callback(text_chunk)
            
            text_response = full_text.strip()
            
            if text_response.startswith("```json"):
                text_response = text_response[7:]
            if text_response.endswith("```"):
                text_response = text_response[:-3]
            
            text_response = text_response.strip()
            audit_logger.log_event("GEMINI_STREAM_RESPONSE", text_response)

            try:
                plan = json.loads(text_response)
                return plan
            except json.JSONDecodeError:
                audit_logger.log_event("PLAN_ERROR", "Failed to parse JSON from Gemini stream.")
                return {
                    "thought": "Failed to parse valid JSON from the AI stream. The response was not in the expected format.",
                    "actions": []
                }

        except Exception as e:
            audit_logger.log_event("API_ERROR", str(e))
            if stream_callback:
                stream_callback(f"\n[Error: {str(e)}]")
            return {
                "thought": f"An error occurred while communicating with the Brain: {str(e)}",
                "actions": []
            }
