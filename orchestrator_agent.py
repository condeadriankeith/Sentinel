import os
import json
import google.generativeai as genai
from dotenv import load_dotenv
from audit_logger import audit_logger

# Load environment variables
load_dotenv()

class OrchestratorAgent:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY not found in .env file.")
        
        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel('gemini-3-flash-preview') # Using the user-specified preview model

        self.system_prompt = """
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

    def _prune_history(self, history: list, max_length: int = 20) -> list:
        """Keeps the history within a manageable size."""
        if not history:
            return []
        
        # If we have too many messages, keep the last N
        # Optional: We could try to keep the very first message if it's the user's intent,
        # but for an autonomous loop, recent context is usually more important.
        if len(history) > max_length:
            return history[-max_length:]
        
        return history

    def _build_context(self, user_query: str, history: list = None) -> list:
        """Helper to build the full message context including history."""
        messages = [
            {"role": "user", "parts": [self.system_prompt]}
        ]
        
        if history:
            # History is expected to be a list of {"role": "user"|"model", "parts": [...]}
            # or simple dicts {"role": "...", "content": "..."} depending on how GUI sends it.
            # Let's assume the GUI sends compatible format or we convert it.
            # tailored for Sentinel GUI which might just send text pairs.
            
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
        # Construct the full prompt context
        messages = self._build_context(user_query, history)

        try:
            response = self.model.generate_content(messages)
            text_response = response.text.strip()
            
            # Remove markdown code blocks if Gemini adds them despite instructions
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
        messages = self._build_context(user_query, history)

        try:
            response = self.model.generate_content(messages, stream=True)
            full_text = ""
            
            for chunk in response:
                text_chunk = chunk.text
                full_text += text_chunk
                if stream_callback:
                    stream_callback(text_chunk)
            
            # Post-processing (same as generate_plan)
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
