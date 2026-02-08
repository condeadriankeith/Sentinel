
const WS_URL = "ws://localhost:8000/ws";

// Initialize state
const state = {
    clientId: 'web_' + Math.random().toString(36).substr(2, 9),
    socket: null,
    connected: false,
    messageHistory: [],
    pendingPlan: null,
    currentStreamContent: '',
    sessionId: null
};

// DOM Elements
const elements = {
    chatContainer: document.getElementById('chat-container'),
    userInput: document.getElementById('user-input'),
    sendBtn: document.getElementById('send-btn'),
    statusBadge: document.getElementById('connection-status'),
    statusText: document.getElementById('status-text'),
    statusDot: document.querySelector('.status-dot'),
    ambientGlow: document.querySelector('.ambient-glow'), // Replaces Orb
    planModal: document.getElementById('plan-modal'),
    planDetails: document.getElementById('modal-actions'), // NOTE: mapped to actions container/body for now, need logic check
    planThought: document.getElementById('modal-thought'),
    rejectBtn: document.getElementById('cancel-plan'), // Updated ID
    approveBtn: document.getElementById('execute-plan'), // Updated ID
    thinkingIndicator: document.getElementById('thinking-indicator')
};

// Initialize Mermaid
mermaid.initialize({ startOnLoad: false, theme: 'neutral' }); // Switch to neutral for light theme

function connectWebSocket() {
    state.socket = new WebSocket(`${WS_URL}/${state.clientId}`);

    // Ping interval to keep connection alive
    // Clear existing interval if any
    if (state.pingInterval) clearInterval(state.pingInterval);

    state.socket.onopen = () => {
        state.connected = true;
        updateStatus(true);
        console.log("Connected to Gateway");

        // Start Ping (every 30s)
        state.pingInterval = setInterval(() => {
            if (state.socket.readyState === WebSocket.OPEN) {
                state.socket.send(JSON.stringify({ type: 'ping' }));
            }
        }, 30000);
    };

    state.socket.onclose = () => {
        state.connected = false;
        updateStatus(false);
        if (state.pingInterval) clearInterval(state.pingInterval);

        console.log("Disconnected from Gateway. Retrying in 3s...");
        setTimeout(connectWebSocket, 3000);
    };

    state.socket.onmessage = (event) => {
        const data = JSON.parse(event.data);
        handleMessage(data);
    };
}

function updateStatus(connected) {
    if (connected) {
        elements.statusBadge.classList.add('connected');
        elements.statusText.textContent = 'Active';
        elements.statusDot.style.backgroundColor = '#059669'; // Green
    } else {
        elements.statusBadge.classList.remove('connected');
        elements.statusText.textContent = 'Disconnected';
        elements.statusDot.style.backgroundColor = '#ef4444'; // Red
    }
}

function handleMessage(data) {
    switch (data.type) {
        case 'connected':
            console.log("Registered as client:", data.client_id);
            break;
        case 'session_init':
            state.sessionId = data.session_id;
            console.log("Session initialized:", state.sessionId);
            break;
        case 'thought':
            setThinkingState(true);
            state.currentStreamContent = ''; // Reset stream buffer
            appendMessage('assistant', data.content);
            break;
        case 'stream':
            // Append to current assistant message
            state.currentStreamContent += data.content;
            updateLastAssistantMessage(state.currentStreamContent);
            break;
        case 'plan_review':
            // Show Plan Review Modal
            handlePlanReview(data.plan, data.thought);
            break;
        case 'tool_log':
            // Show tool execution status
            appendToolLog(data.action, data.status);
            break;
        case 'tool_result':
            // Show tool result
            appendToolResult(data.action, data.result);
            break;
        case 'complete':
            setThinkingState(false);
            state.sessionId = data.session_id;
            break;
        case 'error':
            setThinkingState(false);
            // alert("Error: " + data.message); // Alert is annoying, show in chat
            appendMessage('error', "**System Error:** " + data.message);
            break;
    }
}

function sendMessage() {
    const text = elements.userInput.value.trim();
    if (!text) return;

    // Reset UI
    elements.userInput.value = '';
    adjustTextareaHeight(elements.userInput);

    // Show user message
    appendMessage('user', text);

    // Send to server
    if (state.connected) {
        state.socket.send(JSON.stringify({
            type: 'query',
            query: text,
            session_id: state.sessionId
        }));
        setThinkingState(true);
    } else {
        console.error("Not connected to server.");
        appendMessage('error', "Cannot send message: Disconnected from server.");
    }
}

// --- Plan Review Logic ---
function handlePlanReview(plan, thought) {
    state.pendingPlan = plan;

    // Show response if available
    if (plan.response) {
        appendMessage('assistant', plan.response);
    }

    // Format plan for display
    if (elements.planThought) elements.planThought.innerHTML = marked.parse(thought || "No thought process provided.");

    if (elements.planDetails) {
        elements.planDetails.innerHTML = ''; // Clear previous
        // Simple JSON dump for now, or build a nice list
        const pre = document.createElement('pre');
        pre.textContent = JSON.stringify(plan, null, 2);
        elements.planDetails.appendChild(pre);
    }

    // Show modal
    elements.planModal.classList.add('visible');
    elements.planModal.classList.remove('hidden');
}

if (elements.approveBtn) {
    elements.approveBtn.onclick = () => {
        if (state.socket && state.connected) {
            state.socket.send(JSON.stringify({
                type: 'plan_approval',
                session_id: state.sessionId,
                approved: true
            }));
        }
        closeModal();
    };
}

if (elements.rejectBtn) {
    elements.rejectBtn.onclick = () => {
        if (state.socket && state.connected) {
            state.socket.send(JSON.stringify({
                type: 'plan_approval',
                session_id: state.sessionId,
                approved: false
            }));
        }
        closeModal();
    };
}

// Close button in header
const closeModalBtn = document.getElementById('close-modal');
if (closeModalBtn) {
    closeModalBtn.onclick = closeModal;
}

function closeModal() {
    elements.planModal.classList.remove('visible');
    setTimeout(() => elements.planModal.classList.add('hidden'), 200); // Wait for transition
    state.pendingPlan = null;
}


// --- UI Helpers ---

function appendMessage(role, content) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${role}`;

    // Create inner content wrapper
    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content markdown-body';
    msgDiv.appendChild(contentDiv);

    elements.chatContainer.appendChild(msgDiv);
    state.messageHistory.push({ role, element: contentDiv, content });

    // Render content
    renderMarkdown(contentDiv, content);
    scrollToBottom();
}

function updateLastAssistantMessage(newContent) {
    const lastMsg = state.messageHistory[state.messageHistory.length - 1];
    if (lastMsg && lastMsg.role === 'assistant') {
        renderMarkdown(lastMsg.element, newContent);
        lastMsg.content = newContent;
        scrollToBottom();
    }
}

function renderMarkdown(element, content) {
    // 1. Custom Checkbox rendering
    // Replace - [ ] with <input type="checkbox" disabled>
    // Replace - [x] with <input type="checkbox" checked disabled>
    // Note: marked might handle this if enabled, but let's be custom

    // 2. Mermaid Pre-processing
    // Mark mermaid blocks so we can render them after HTML insertion

    // Use marked for base HTML
    element.innerHTML = marked.parse(content);

    // 3. Post-process Mermaid
    // Find <code class="language-mermaid"> blocks and render them
    element.querySelectorAll('code.language-mermaid').forEach((block, index) => {
        const id = `mermaid-${Date.now()}-${index}`;
        const graphDefinition = block.textContent;
        const parentPre = block.parentElement;

        // Create a div for mermaid
        const div = document.createElement('div');
        div.id = id;
        div.className = 'mermaid';
        div.textContent = graphDefinition;

        // Replace pre block with div
        parentPre.replaceWith(div);

        // Render
        try {
            mermaid.init(undefined, div);
        } catch (e) {
            console.error("Mermaid error:", e);
            div.innerHTML = `<span style="color:red">Mermaid Error: ${e.message}</span>`;
        }
    });
}

function appendToolLog(action, status) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `message tool`;
    const actionName = action.type || 'Action';

    // Clean params for display
    const params = { ...action };
    delete params.type;
    const paramStr = JSON.stringify(params).slice(0, 100);

    msgDiv.textContent = `🛠️ ${actionName}: ${paramStr} [${status}]`;
    elements.chatContainer.appendChild(msgDiv);
    scrollToBottom();
}

function appendToolResult(action, result) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `message tool-result`;
    
    // Create inner content wrapper
    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content markdown-body';
    msgDiv.appendChild(contentDiv);

    let displayResult = result;
    if (typeof result === 'object') {
        displayResult = "```json\n" + JSON.stringify(result, null, 2) + "\n```";
    } else if (typeof result === 'string') {
        // Check if it's an image path
        const isImage = /\.(png|jpg|jpeg|gif|webp)$/i.test(result) && (result.includes('/') || result.includes('\\'));
        if (isImage) {
            // For local paths, we might need to serve them via the gateway
            // sentinel_gateway.py should handle /files/ path
            const filename = result.split(/[\\/]/).pop();
            displayResult = `![Screenshot](/files/${filename})`;
        } else if (result.includes('\n') || result.length > 50) {
            // If it's long or multi-line, check if it's likely code/output
            if (!result.startsWith('```')) {
                displayResult = "```\n" + result + "\n```";
            }
        }
    }

    contentDiv.innerHTML = `<div class="result-label">✅ Result:</div>` + marked.parse(displayResult);
    
    elements.chatContainer.appendChild(msgDiv);
    scrollToBottom();
}

function scrollToBottom() {
    elements.chatContainer.scrollTop = elements.chatContainer.scrollHeight;
}

function setThinkingState(isThinking) {
    if (elements.ambientGlow) {
        if (isThinking) {
            elements.ambientGlow.classList.add('orb-thinking');
        } else {
            elements.ambientGlow.classList.remove('orb-thinking');
        }
    }
    
    if (elements.thinkingIndicator) {
        if (isThinking) {
            elements.thinkingIndicator.classList.remove('hidden');
            scrollToBottom();
        } else {
            elements.thinkingIndicator.classList.add('hidden');
        }
    }
}

// Auto-resize textarea
function adjustTextareaHeight(el) {
    el.style.height = 'auto';
    el.style.height = (el.scrollHeight) + 'px';
}

// --- Event Listeners ---

if (elements.sendBtn) {
    elements.sendBtn.addEventListener('click', sendMessage);
}

if (elements.userInput) {
    elements.userInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    elements.userInput.addEventListener('input', (e) => adjustTextareaHeight(e.target));
}

// Start connection
connectWebSocket();
