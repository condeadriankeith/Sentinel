
/**
 * Sentinel AI Brain Bridge
 * Handles communication between the Python backend and Puter.js running in the browser.
 */

const BRIDGE_PORT = 8765;
const DEFAULT_MODEL = 'deepseek/deepseek-v3.2-speciale';
let bridgeWs = null;
let bridgeAuthReady = false;

// Logger specifically for the bridge (can be hidden or shown in debug console)
function bridgeLog(msg, type = 'info') {
    console.log(`[Bridge:${type}] ${msg}`);
    // Optional: Update a status indicator in the UI if it exists
    const statusText = document.getElementById('status-text');
    if (statusText && type === 'error') {
        statusText.textContent = 'Brain Disconnected';
        document.getElementById('connection-status').classList.add('error');
    } else if (statusText && type === 'success') {
        // Don't overwrite main connection status unless it's critical
    }
}

async function initBridgeAuth() {
    bridgeLog('Initializing Puter.js...');
    try {
        // Puter.js is loaded from CDN in index.html
        if (typeof puter === 'undefined') {
            throw new Error('Puter.js not loaded');
        }
        bridgeAuthReady = true;
        bridgeLog('Puter.js ready - auth will happen on first AI request', 'success');
        return true;
    } catch (e) {
        bridgeLog(`Failed to init Puter.js: ${e.message}`, 'error');
        return false;
    }
}

async function handleBridgeAIRequest(requestId, prompt, options = {}) {
    const model = options.model || DEFAULT_MODEL;

    try {
        bridgeLog(`Sending to ${model}...`, 'thinking');

        let fullContent = '';
        let reasoning = '';

        if (options.stream !== false) {
            const stream = await puter.ai.chat(prompt, { model: model, stream: true });
            for await (const part of stream) {
                if (part?.reasoning) reasoning += part.reasoning;
                else if (part?.text) fullContent += part.text;
            }
        } else {
            const response = await puter.ai.chat(prompt, { model: model });
            fullContent = response.message?.content || String(response);
        }

        bridgeLog(`Response received (${fullContent.length} chars)`, 'success');

        return { requestId, success: true, content: fullContent, reasoning: reasoning || null, model };
    } catch (error) {
        bridgeLog(`AI Error: ${error.message}`, 'error');
        return { requestId, success: false, error: error.message };
    }
}

function connectBridgeWebSocket() {
    bridgeLog('Connecting to Sentinel Brain Backend...', 'info');

    try {
        bridgeWs = new WebSocket(`ws://localhost:${BRIDGE_PORT}`);
    } catch (e) {
        bridgeLog('WebSocket init failed', 'error');
        setTimeout(connectBridgeWebSocket, 3000);
        return;
    }

    bridgeWs.onopen = () => {
        bridgeLog('Connected to Sentinel Brain Backend', 'success');
        bridgeWs.send(JSON.stringify({ type: 'bridge_ready' }));
    };

    bridgeWs.onmessage = async (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.type === 'ai_request') {
                bridgeLog(`Processing AI Request: "${data.prompt.substring(0, 20)}..."`, 'info');
                const result = await handleBridgeAIRequest(data.requestId, data.prompt, data.options || {});
                bridgeWs.send(JSON.stringify({ type: 'ai_response', ...result }));
            } else if (data.type === 'ping') {
                bridgeWs.send(JSON.stringify({ type: 'pong' }));
            }
        } catch (err) {
            bridgeLog(`Message error: ${err.message}`, 'error');
        }
    };

    bridgeWs.onclose = () => {
        bridgeLog('Disconnected from Brain Backend', 'warning');
        setTimeout(connectBridgeWebSocket, 3000);
    };

    bridgeWs.onerror = (err) => {
        bridgeLog('WebSocket Error', 'error');
    };
}

// Initialize on load
window.addEventListener('load', async () => {
    await initBridgeAuth();
    connectBridgeWebSocket();
});
