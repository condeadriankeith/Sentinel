"""
Sentinel Gateway Server
FastAPI-based server that manages the agent's "brain" and "hands".
Implements the Agentic Gateway Architecture.
"""
import asyncio
import uuid
from typing import Dict, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from orchestrator_agent import OrchestratorAgent
from executor_agent import SecurityValidator, Toolkit, LaneQueue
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
        self.lane_queue: Optional[LaneQueue] = None
        self.sessions: Dict[str, dict] = {}
        self.websocket_connections: Dict[str, WebSocket] = {}
    
    def initialize(self):
        """Initialize all components."""
        audit_logger.log_event("GATEWAY_INIT", "Initializing Gateway components...")
        
        self.orchestrator = OrchestratorAgent()
        self.validator = SecurityValidator()
        self.toolkit = Toolkit(self.validator)
        self.lane_queue = LaneQueue()
        self.lane_queue.set_toolkit(self.toolkit)
        
        audit_logger.log_event("GATEWAY_READY", "All components initialized successfully")
    
    def shutdown(self):
        """Cleanup on shutdown."""
        if self.lane_queue:
            self.lane_queue.shutdown()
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
    state.initialize()
    yield
    # Shutdown
    state.shutdown()


# ============================================================================
# FastAPI Application
# ============================================================================

app = FastAPI(
    title="Sentinel Gateway",
    description="Agentic Gateway for Project Sentinel - manages AI brain and execution hands",
    version="1.0.0",
    lifespan=lifespan
)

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
    """Health check endpoint."""
    return {"status": "online", "service": "Sentinel Gateway"}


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
    task_ids = []
    for action in actions:
        # Validate action first
        validation = state.validator.validate(action)
        if validation["allowed"]:
            task_id = state.lane_queue.enqueue(action)
            task_ids.append(task_id)
    
    return ChatResponse(
        task_id=task_ids[0] if task_ids else "none",
        thought=thought,
        actions=actions,
        status=status
    )


@app.get("/queue/status", response_model=QueueStatusResponse)
async def queue_status():
    """Get the current status of the Lane Queue."""
    if not state.lane_queue:
        raise HTTPException(status_code=503, detail="Lane Queue not initialized")
    
    status = state.lane_queue.get_queue_status()
    return QueueStatusResponse(**status)


@app.post("/memory/consolidate")
async def consolidate_memory():
    """Trigger memory consolidation (transcript to SOUL.md)."""
    if not state.orchestrator:
        raise HTTPException(status_code=503, detail="Orchestrator not initialized")
    
    result = state.orchestrator.consolidate_memory()
    return {"result": result}


@app.post("/memory/reload")
async def reload_soul():
    """Reload SOUL memory from disk."""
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
    Streams thoughts, tool execution logs, and final answers back to the client.
    
    Message format:
    - {"type": "connected", "client_id": "..."}
    - {"type": "thought", "content": "..."}
    - {"type": "tool_log", "action": {...}, "status": "queued|executing|completed"}
    - {"type": "result", "content": "..."}
    - {"type": "error", "message": "..."}
    """
    await websocket.accept()
    state.websocket_connections[client_id] = websocket
    
    audit_logger.log_event("WS_CONNECT", f"Client connected: {client_id}")
    
    # Send connection confirmation
    await websocket.send_json({
        "type": "connected",
        "client_id": client_id
    })
    
    try:
        while True:
            # Receive messages from client
            data = await websocket.receive_json()
            
            if data.get("type") == "query":
                query = data.get("query", "")
                session_id = data.get("session_id")
                
                # Get or create session
                if not session_id or not state.get_session(session_id):
                    session_id = state.create_session()
                
                session = state.get_session(session_id)
                history = session.get("history", [])
                
                # Stream callback for real-time updates
                async def stream_to_ws(chunk: str):
                    await websocket.send_json({
                        "type": "stream",
                        "content": chunk
                    })
                
                # Generate plan with streaming
                # Note: For true streaming, we'd need to modify generate_plan_stream
                # to work with async callbacks. For now, we'll send the full response.
                plan = state.orchestrator.generate_plan(query, history)
                
                # Send thought
                await websocket.send_json({
                    "type": "thought",
                    "content": plan.get("thought", "")
                })
                
                # Process and send actions
                actions = plan.get("actions", [])
                for action in actions:
                    validation = state.validator.validate(action)
                    
                    await websocket.send_json({
                        "type": "tool_log",
                        "action": action,
                        "validation": validation,
                        "status": "queued" if validation["allowed"] else "blocked"
                    })
                    
                    if validation["allowed"]:
                        # Execute through lane queue and get result
                        result = state.lane_queue.enqueue_and_wait(action)
                        
                        await websocket.send_json({
                            "type": "tool_result",
                            "action": action,
                            "result": result
                        })
                
                # Update session history
                session["history"].append({"role": "user", "content": query})
                session["history"].append({"role": "assistant", "content": plan.get("thought", "")})
                
                # Send completion
                await websocket.send_json({
                    "type": "complete",
                    "status": plan.get("status", "completed"),
                    "session_id": session_id
                })
            
            elif data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    
    except WebSocketDisconnect:
        audit_logger.log_event("WS_DISCONNECT", f"Client disconnected: {client_id}")
    except Exception as e:
        audit_logger.log_event("WS_ERROR", f"WebSocket error for {client_id}: {e}")
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })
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
