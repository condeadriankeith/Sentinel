"""
Sentinel Gateway Server
FastAPI-based server that manages the agent's "brain" and "hands".
Implements the Agentic Gateway Architecture.
"""
import asyncio
import uuid
import logging
from typing import Dict, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from orchestrator_agent import OrchestratorAgent
from executor_agent import SecurityValidator, Toolkit, AdaptiveGridExecutor, TaskStatus
from audit_logger import audit_logger


# ============================================================================
# Models
# ============================================================================

class SessionResponse(BaseModel):
    """Response for session creation."""
    session_id: str
    message: str


class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    query: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""
    task_id: str
    thought: str
    actions: list
    status: str


class QueueStatusResponse(BaseModel):
    """Response for queue status."""
    queue_size: int
    write_pending: bool
    current_task: Optional[str]


# ============================================================================
# State Management
# ============================================================================

class GatewayState:
    """
    Singleton state manager for the Gateway.
    Initializes OrchestratorAgent and Toolkit once at startup.
    """
    def __init__(self):
        self.orchestrator: Optional[OrchestratorAgent] = None
        self.validator: Optional[SecurityValidator] = None
        self.toolkit: Optional[Toolkit] = None
        self.executor: Optional[AdaptiveGridExecutor] = None
        self.sessions: Dict[str, dict] = {}
        self.websocket_connections: Dict[str, WebSocket] = {}
        self.pending_approvals: Dict[str, dict] = {} # For plan approval events
    
    async def initialize(self):
        """Initialize all components."""
        print("[Gateway] Initializing components...")
        audit_logger.log_event("GATEWAY_INIT", "Initializing Gateway components...")
        
        try:
            self.orchestrator = OrchestratorAgent()
            print("[Gateway] Orchestrator Brain initialized.")
            
            self.validator = SecurityValidator()
            self.toolkit = Toolkit(self.validator)
            self.executor = AdaptiveGridExecutor(self.toolkit)
            print("[Gateway] Executor Hands initialized.")

            # Pre-load the AI Brain bridge (non-blocking) so it's ready for the frontend
            self.orchestrator.preload_bridge()

            # Browser launch removed as per user request to use default system browser (via RunWebSentinel.bat)
            
            audit_logger.log_event("GATEWAY_READY", "All components initialized successfully")
            print("[Gateway] System READY.")
            
        except Exception as e:
            print(f"[Gateway] CRITICAL INIT ERROR: {e}")
            audit_logger.log_event("GATEWAY_INIT_ERROR", str(e))
            raise e
    
    def shutdown(self):
        """Cleanup on shutdown."""
        print("[Gateway] Shutting down...")
        if self.executor:
            self.executor.shutdown()
        # Close browser if open
        if self.toolkit and self.toolkit._browser:
            self.toolkit._browser.close()
        
        audit_logger.log_event("GATEWAY_SHUTDOWN", "Gateway shutting down")
    
    def create_session(self) -> str:
        """Create a new session and return its ID."""
        session_id = str(uuid.uuid4())[:8]
        self.sessions[session_id] = {
            "history": [],
            "created_at": asyncio.get_event_loop().time() if asyncio.get_event_loop().is_running() else 0
        }
        audit_logger.log_event("SESSION_CREATE", f"New session: {session_id}")
        return session_id
    
    def get_session(self, session_id: str) -> Optional[dict]:
        """Get session data by ID."""
        return self.sessions.get(session_id)


# Global state instance
state = GatewayState()


# ============================================================================
# Lifespan Management
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - startup and shutdown."""
    # Startup
    await state.initialize()
    yield
    # Shutdown
    state.shutdown()


# ============================================================================
# FastAPI Application
# ============================================================================

from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os

# ... (imports remain)

app = FastAPI(
    title="Sentinel Gateway",
    description="Agentic Gateway for Project Sentinel - manages AI brain and execution hands",
    version="1.0.0",
    lifespan=lifespan
)

# Mount static files
# Ensure 'web' directory exists relative to this script
WEB_DIR = os.path.join(os.path.dirname(__file__), "web")
if os.path.exists(WEB_DIR):
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

# CORS middleware for GUI client
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict to specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# REST Endpoints
# ============================================================================

@app.get("/")
async def root():
    """Serve the Web Frontend."""
    index_path = os.path.join(WEB_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"status": "online", "service": "Sentinel Gateway", "message": "Web frontend not found at /web/index.html"}

@app.get("/css/{path:path}")
async def serve_css(path: str):
    return FileResponse(os.path.join(WEB_DIR, "css", path))

@app.get("/js/{path:path}")
async def serve_js(path: str):
    return FileResponse(os.path.join(WEB_DIR, "js", path))

@app.get("/files/{path:path}")
async def serve_file(path: str):
    """Serve files from the project directory or sandbox."""
    # Try Sandbox first
    sandbox_path = os.path.join(os.getcwd(), "Sentinel_Sandbox", path)
    if os.path.exists(sandbox_path):
        return FileResponse(sandbox_path)
    
    # Try relative to root
    root_path = os.path.join(os.getcwd(), path)
    if os.path.exists(root_path):
        return FileResponse(root_path)
        
    raise HTTPException(status_code=404, detail="File not found")


@app.post("/session/start", response_model=SessionResponse)
async def start_session():
    """
    Initialize a new session.
    Returns a session_id for tracking conversation history.
    """
    session_id = state.create_session()
    audit_logger.start_new_session()
    
    return SessionResponse(
        session_id=session_id,
        message="Session created successfully"
    )

async def process_query(session_id: str, query: str, websocket: WebSocket):
    """
    Background task to process a query and stream results via WebSocket.
    """
    try:
        session = state.get_session(session_id)
        history = session.get("history", [])
        
        # 1. Thought Plan
        print(f"[Brain] Thinking about: {query}")
        
        # We need to run the blocking orchestrator in a thread to not block WS
        loop = asyncio.get_event_loop()
        plan = await loop.run_in_executor(None, state.orchestrator.generate_plan, query, history)
        
        thought = plan.get("thought", "")
        actions = plan.get("actions", [])
        status = plan.get("status", "completed")
        
        # Send Thought to UI
        display_content = plan.get("response") if (plan.get("response") and not actions) else thought
        await websocket.send_json({
            "type": "thought", 
            "content": display_content,
            "session_id": session_id
        })
        
        # Update History
        session["history"].append({"role": "user", "content": query})
        session["history"].append({"role": "assistant", "content": thought})
        
        # 2. Plan Review (if needed)
        plan_data = {"thought": thought, "actions": actions, "response": plan.get("response")}
        
        # Check if any action requires confirmation
        needs_confirmation = False
        for action in actions:
            # We can use the validator to check risk
            validation = state.validator.validate(action)
            is_risky = validation.get("risk") == "CRITICAL"
            if is_risky or state.validator.requires_confirmation(action, validation):
                needs_confirmation = True
                break
        
        if actions and needs_confirmation:
             # Create an event for approval
            approval_event = asyncio.Event()
            state.pending_approvals[session_id] = {
                "event": approval_event,
                "approved": False,
                "plan": plan_data
            }
            
            # Send Plan Review Request
            await websocket.send_json({
                "type": "plan_review",
                "thought": thought,
                "plan": actions,
                "session_id": session_id
            })
            
            print(f"[Gateway] Waiting for user approval for session {session_id}...")
            # Wait for approval
            await approval_event.wait()
            
            decision = state.pending_approvals[session_id]["approved"]
            del state.pending_approvals[session_id]
            
            if not decision:
                print(f"[Gateway] Plan rejected by user.")
                await websocket.send_json({
                    "type": "complete",
                    "session_id": session_id,
                    "status": "rejected"
                })
                return # Stop execution

        # 3. Execution
        if not actions:
            await websocket.send_json({
                "type": "complete",
                "session_id": session_id
            })
            return

        print(f"[Gateway] Dispatching {len(actions)} actions to Adaptive Grid...")
        
        # Track completion for the main loop
        completion_event = asyncio.Event()
        pending_tasks = set()
        
        # Optimize lookups
        actions_dict = {a.get("task_id", f"unknown_{i}"): a for i, a in enumerate(actions)}

        def on_task_finish(tid, status, result, error):
            # This is called from a worker thread
            # We need to send the result back via WebSocket
            # Since websocket.send_json is async, we use the event loop
            
            async def notify():
                # Use O(1) dictionary lookup instead of linear scan
                action = actions_dict.get(tid, {"task_id": tid})
                
                await websocket.send_json({
                    "type": "tool_result",
                    "action": action,
                    "result": result or error or f"Status: {status.value}"
                })
                
                pending_tasks.discard(tid)
                if not pending_tasks:
                    completion_event.set()

            asyncio.run_coroutine_threadsafe(notify(), loop)

        # Initial tool logs for UI
        for action in actions:
            tid = action.get("task_id") or "unknown"
            pending_tasks.add(tid)
            await websocket.send_json({
                "type": "tool_log",
                "action": action,
                "status": "Queued (Parallel Grid)"
            })

        # Submit the plan
        state.executor.submit_plan(actions, on_task_complete=on_task_finish)
        
        # Wait for all tasks to complete
        await completion_event.wait()
        
        # 4. Completion
        await websocket.send_json({
            "type": "complete",
            "session_id": session_id
        })
        print(f"[Gateway] Request completed.")

    except Exception as e:
        print(f"[Gateway] Process Error: {e}")
        import traceback
        traceback.print_exc()
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })

@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Accept user queries and process them through the orchestrator.
    Pushes actions to the Lane Queue for serial execution.
    """
    if not state.orchestrator:
        raise HTTPException(status_code=503, detail="Gateway not initialized")
    
    # Get or create session
    session_id = request.session_id
    if not session_id or not state.get_session(session_id):
        session_id = state.create_session()
    
    session = state.get_session(session_id)
    history = session.get("history", [])
    
    # Generate plan from orchestrator
    plan = state.orchestrator.generate_plan(request.query, history)
    
    thought = plan.get("thought", "")
    actions = plan.get("actions", [])
    status = plan.get("status", "completed")
    
    # Update session history
    session["history"].append({"role": "user", "content": request.query})
    session["history"].append({"role": "assistant", "content": thought})
    
    # Queue actions for execution (if any valid actions)
    task_ids = state.executor.submit_plan(actions)
    
    return ChatResponse(
        task_id=task_ids[0] if task_ids else "none",
        thought=thought,
        actions=actions,
        status=status
    )


@app.get("/queue/status", response_model=QueueStatusResponse)
async def queue_status():
    """Get the current queue status."""
    if not state.executor:
        raise HTTPException(status_code=503, detail="Executor not initialized")
    
    # Return a simplified status
    with state.executor._task_lock:
        pending = [t for t in state.executor._tasks.values() if t.status == TaskStatus.PENDING]
        running = [t for t in state.executor._tasks.values() if t.status == TaskStatus.RUNNING]
        
    status = {
        "queue_size": len(pending),
        "write_pending": any(t.action.get("type") == "file_write" for t in running),
        "current_task": running[0].task_id if running else None
    }
    return QueueStatusResponse(**status)


@app.post("/memory/consolidate")
async def consolidate_memory():
    """Trigger memory consolidation."""
    if not state.orchestrator:
        raise HTTPException(status_code=503, detail="Orchestrator not initialized")
    
    result = state.orchestrator.consolidate_memory()
    return {"result": result}


@app.post("/memory/reload")
async def reload_soul():
    """Reload SOUL memory."""
    if not state.orchestrator:
        raise HTTPException(status_code=503, detail="Orchestrator not initialized")
    
    state.orchestrator.reload_soul()
    return {"result": "SOUL memory reloaded"}


# ============================================================================
# WebSocket Endpoint
# ============================================================================

@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    """
    WebSocket endpoint for real-time streaming.
    Handles connection and spawns background tasks for queries.
    """
    try:
        await websocket.accept()
        print(f"[WS] Connection accepted from: {client_id}")
        state.websocket_connections[client_id] = websocket
        
        audit_logger.log_event("WS_CONNECT", f"Client connected: {client_id}")
        
        # Send connection confirmation
        await websocket.send_json({
            "type": "connected",
            "client_id": client_id
        })
        
        while True:
            # Receive messages from client
            try:
                data = await websocket.receive_json()
                msg_type = data.get("type")
                
                # print(f"[WS] Received: {msg_type}") # Verbose
                
                session_id = data.get("session_id")
                if session_id and not state.get_session(session_id):
                    session_id = state.create_session()
                
                if msg_type == "query":
                    query = data.get("query", "")
                    
                    # Ensure Session ID exists
                    if not session_id or not state.get_session(session_id):
                        session_id = state.create_session()
                        await websocket.send_json({"type": "session_init", "session_id": session_id})
                    
                    # Spawn background task for processing
                    asyncio.create_task(process_query(session_id, query, websocket))
                
                elif msg_type == "plan_approval":
                    # Handle approval decision
                    approved = data.get("approved", False)
                    if session_id in state.pending_approvals:
                        pending = state.pending_approvals[session_id]
                        pending["approved"] = approved
                        pending["event"].set() # Wake up the processing task
                
                elif msg_type == "ping":
                    await websocket.send_json({"type": "pong"})

                elif msg_type == "undo":
                    from undo_manager import undo_manager
                    success, message = undo_manager.undo_last()
                    await websocket.send_json({
                        "type": "undo_result",
                        "success": success,
                        "message": message
                    })

                elif msg_type == "stop":
                    if state.executor:
                        state.executor.stop_requested = True
                        print("[Gateway] Execution stop requested by user.")

            except WebSocketDisconnect:
                print(f"[WS] Client disconnected: {client_id}")
                audit_logger.log_event("WS_DISCONNECT", f"Client disconnected: {client_id}")
                break
            except Exception as e:
                print(f"[WS] Message Error: {e}")
                audit_logger.log_event("WS_MSG_ERROR", f"Error handling message: {e}")
                break
    
    except Exception as e:
        print(f"[WS] Connection Error: {e}")
        audit_logger.log_event("WS_ERROR", f"WebSocket error for {client_id}: {e}")
    finally:
        if client_id in state.websocket_connections:
            del state.websocket_connections[client_id]


# ============================================================================
# Entry Point
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    print("=" * 60)
    print(" SENTINEL GATEWAY SERVER")
    print("=" * 60)
    print("Starting server on http://localhost:8000")
    print("API docs available at http://localhost:8000/docs")
    print("=" * 60)
    
    uvicorn.run(
        "sentinel_gateway:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )
