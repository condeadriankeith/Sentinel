import { useState, useEffect, useRef } from 'react';
import { Send, Terminal, Shield, Play, Square, Loader2, Undo2, Ban } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import './index.css';

function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [isConnected, setIsConnected] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [sessionInfo, setSessionInfo] = useState({ id: null, status: 'disconnected' });

  const wsRef = useRef(null);
  const messagesEndRef = useRef(null);

  // Auto-scroll
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // WebSocket Connection
  useEffect(() => {
    connectWebSocket();
    return () => {
      if (wsRef.current) wsRef.current.close();
    };
  }, []);

  const connectWebSocket = () => {
    setSessionInfo(prev => ({ ...prev, status: 'connecting' }));

    // In a real scenario, this connects to the python gateway
    const ws = new WebSocket('ws://localhost:8000/ws/tauri-client-' + Math.floor(Math.random() * 1000));

    ws.onopen = () => {
      setIsConnected(true);
      setSessionInfo(prev => ({ ...prev, status: 'connected' }));
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        handleServerMessage(data);
      } catch (e) {
        console.error("Failed to parse message", e);
      }
    };

    ws.onclose = () => {
      setIsConnected(false);
      setSessionInfo(prev => ({ ...prev, status: 'disconnected' }));
      // Optional: Auto-reconnect logic
      setTimeout(connectWebSocket, 5000);
    };

    wsRef.current = ws;
  };

  const handleServerMessage = (data) => {
    switch(data.type) {
      case 'session_init':
        setSessionInfo(prev => ({ ...prev, id: data.session_id }));
        break;

      case 'plan_review':
        setMessages(prev => [...prev, {
          id: Date.now(),
          role: 'system',
          type: 'plan',
          thought: data.thought,
          actions: data.plan,
          sessionId: data.session_id
        }]);
        setIsProcessing(false);
        break;

      case 'tool_log':
        setMessages(prev => [...prev, {
          id: Date.now(),
          role: 'system',
          type: 'log',
          action: data.action,
          status: data.status
        }]);
        break;

      case 'tool_result':
        setMessages(prev => [...prev, {
            id: Date.now(),
            role: 'system',
            type: 'result',
            action: data.action,
            result: data.result
        }]);
        break;

      case 'thought':
        setMessages(prev => [...prev, {
            id: Date.now(),
            role: 'assistant',
            type: 'thought',
            content: data.thought
        }]);
        break;

      case 'undo_result':
         setMessages(prev => [...prev, {
            id: Date.now(),
            role: 'system',
            type: 'result',
            action: { type: 'undo' },
            result: data.message
        }]);
        break;

      case 'complete':
        setIsProcessing(false);
        break;

      case 'error':
        setMessages(prev => [...prev, {
          id: Date.now(),
          role: 'system',
          type: 'error',
          content: data.message
        }]);
        setIsProcessing(false);
        break;
    }
  };

  const sendMessage = (e) => {
    e.preventDefault();
    if (!input.trim() || !isConnected || isProcessing) return;

    const query = input;
    setInput('');
    setIsProcessing(true);

    // Add user message
    setMessages(prev => [...prev, { id: Date.now(), role: 'user', content: query }]);

    // Send to server
    wsRef.current.send(JSON.stringify({
      type: 'query',
      query: query,
      session_id: sessionInfo.id
    }));
  };

  const handlePlanApproval = (sessionId, approved) => {
    wsRef.current.send(JSON.stringify({
      type: 'plan_approval',
      session_id: sessionId,
      approved: approved
    }));

    setMessages(prev => prev.map(msg =>
      msg.type === 'plan' ? { ...msg, type: 'plan_answered', approved } : msg
    ));

    if (approved) setIsProcessing(true);
  };

  const handleUndo = () => {
    if (!isConnected) return;
    wsRef.current.send(JSON.stringify({
      type: 'undo',
      session_id: sessionInfo.id
    }));
  };

  const handleStop = () => {
     if (!isConnected) return;
     wsRef.current.send(JSON.stringify({
      type: 'stop',
      session_id: sessionInfo.id
    }));
    setIsProcessing(false);
    setMessages(prev => [...prev, {
      id: Date.now(), role: 'system', type: 'error', content: 'Execution stopped by user.'
    }]);
  };

  return (
    <div className="flex flex-col h-screen bg-[#111] text-[#ededed] font-sans">
      {/* Header */}
      <header className="flex items-center justify-between px-6 py-4 bg-[#1a1a1a] border-b border-[#333]">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded bg-gradient-to-br from-[#47C9FF] to-[#A46DD6] flex items-center justify-center shadow-lg shadow-[#47C9FF]/20">
            <Terminal size={18} className="text-white" />
          </div>
          <h1 className="text-xl font-bold tracking-tight">Sentinel</h1>
          <span className="px-2 py-0.5 ml-2 text-[10px] font-bold text-[#F97316] uppercase border border-[#F97316]/30 bg-[#F97316]/10 rounded tracking-wider">
            Agent Mode
          </span>
        </div>

        <div className="flex items-center gap-4 text-sm">
          <button
            onClick={handleUndo}
            className="p-1.5 text-gray-400 hover:text-white bg-[#222] hover:bg-[#333] rounded transition-colors"
            title="Undo Last File Action"
          >
            <Undo2 size={16} />
          </button>
          <button
            onClick={handleStop}
            disabled={!isProcessing}
            className="p-1.5 text-red-400 hover:text-white bg-red-950/30 hover:bg-red-900/50 disabled:opacity-50 disabled:hover:bg-red-950/30 rounded transition-colors"
            title="Stop Execution"
          >
            <Ban size={16} />
          </button>

          <div className="flex items-center gap-2 border-l border-[#333] pl-4">
            <div className={`w-2 h-2 rounded-full ${isConnected ? 'bg-green-500 shadow-[0_0_8px_rgba(34,197,94,0.6)]' : 'bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.6)]'}`}></div>
            <span className="text-[#888]">{isConnected ? 'Connected' : 'Disconnected'}</span>
          </div>
        </div>
      </header>

      {/* Main Chat Area */}
      <main className="flex-1 overflow-y-auto p-6 flex flex-col gap-6">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center opacity-60">
            <div className="w-24 h-24 mb-6 rounded-full bg-gradient-to-br from-[#47C9FF]/20 to-[#F97316]/20 border border-[#47C9FF]/30 flex items-center justify-center animate-pulse">
              <Terminal size={40} className="text-[#47C9FF]" />
            </div>
            <h2 className="text-2xl font-light mb-2">How can I help you today?</h2>
            <p className="text-sm text-[#888] max-w-md">I can run commands, automate tasks, interact with files, and browse the web on your local machine.</p>
          </div>
        )}

        {messages.map((msg) => (
          <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[85%] rounded-xl p-4 ${
              msg.role === 'user'
                ? 'bg-[#2a2a2a] border border-[#444]'
                : msg.type === 'plan'
                ? 'bg-[#1e293b] border border-[#3b82f6]/50 shadow-lg'
                : msg.type === 'error'
                ? 'bg-[#451a1a] border border-[#ef4444]/50'
                : 'bg-[#1a1a1a] border border-[#333]'
            }`}>

              {/* User Message */}
              {msg.role === 'user' && (
                <div className="text-[15px] leading-relaxed whitespace-pre-wrap">{msg.content}</div>
              )}

               {/* Assistant Thought Message */}
               {msg.type === 'thought' && (
                <div className="text-[15px] leading-relaxed prose prose-invert prose-p:my-1 prose-pre:bg-[#000] prose-pre:border prose-pre:border-[#333]">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                </div>
              )}

              {/* Error Message */}
              {msg.type === 'error' && (
                <div className="flex flex-col gap-2">
                  <div className="flex items-center gap-2 text-red-400 font-medium">
                    <Shield size={16} /> Error
                  </div>
                  <div className="font-mono text-xs text-red-200 bg-red-950/50 p-3 rounded">
                    {msg.content}
                  </div>
                </div>
              )}

              {/* Plan Review Request */}
              {msg.type === 'plan' && (
                <div className="flex flex-col gap-4">
                  <div className="flex items-center gap-2 text-[#47C9FF] font-semibold border-b border-[#333] pb-2">
                    <Shield size={18} /> Action Approval Required
                  </div>

                  <div className="text-sm text-gray-300 italic bg-black/20 p-3 rounded border border-white/5">
                    "{msg.thought}"
                  </div>

                  <div className="flex flex-col gap-2">
                    <span className="text-xs uppercase tracking-wider text-gray-500 font-bold">Proposed Actions:</span>
                    {msg.actions.map((act, i) => (
                      <div key={i} className="flex flex-col bg-black/40 p-3 rounded-lg border border-white/10">
                        <span className="text-sm font-bold text-[#A46DD6]">{act.type}</span>
                        <pre className="text-xs font-mono text-gray-400 mt-1 overflow-x-auto whitespace-pre-wrap">
                          {JSON.stringify(act.params, null, 2)}
                        </pre>
                      </div>
                    ))}
                  </div>

                  <div className="flex gap-3 mt-2">
                    <button
                      onClick={() => handlePlanApproval(msg.sessionId, false)}
                      className="flex-1 py-2 px-4 rounded bg-[#333] hover:bg-[#444] text-white text-sm font-medium transition-colors"
                    >
                      Reject
                    </button>
                    <button
                      onClick={() => handlePlanApproval(msg.sessionId, true)}
                      className="flex-1 py-2 px-4 rounded bg-[#47C9FF]/20 hover:bg-[#47C9FF]/30 text-[#47C9FF] border border-[#47C9FF]/50 text-sm font-medium transition-colors"
                    >
                      Approve & Execute
                    </button>
                  </div>
                </div>
              )}

              {/* Answered Plan */}
              {msg.type === 'plan_answered' && (
                <div className="text-sm opacity-50 flex items-center gap-2">
                  <Shield size={14} />
                  Plan {msg.approved ? 'Approved' : 'Rejected'}
                </div>
              )}

              {/* Tool Execution Log */}
              {msg.type === 'log' && (
                <div className="flex items-center gap-3 text-sm text-[#888]">
                  <Loader2 size={14} className="animate-spin text-[#47C9FF]" />
                  <span>Executing <b>{msg.action.type}</b>: {msg.status}</span>
                </div>
              )}

              {/* Tool Result */}
              {msg.type === 'result' && (
                <div className="flex flex-col gap-2 w-full">
                  <span className="text-xs uppercase tracking-wider text-[#A46DD6] font-bold">{msg.action.type} Result</span>
                  <div className="font-mono text-[13px] text-green-400 bg-black/40 p-3 rounded overflow-x-auto whitespace-pre-wrap border border-green-900/30 max-h-96">
                    {typeof msg.result === 'object' ? JSON.stringify(msg.result, null, 2) : msg.result}
                  </div>
                </div>
              )}

            </div>
          </div>
        ))}

        {isProcessing && !messages.some(m => m.type === 'plan') && (
          <div className="flex justify-start">
             <div className="flex items-center gap-3 bg-[#1a1a1a] border border-[#333] rounded-xl p-4 text-[#888] text-sm">
                <Loader2 size={16} className="animate-spin text-[#47C9FF]" />
                Thinking and processing...
             </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </main>

      {/* Input Area */}
      <footer className="p-6 pt-0">
        <form
          onSubmit={sendMessage}
          className="relative flex items-center bg-[#1a1a1a] border border-[#333] focus-within:border-[#47C9FF]/50 rounded-xl overflow-hidden transition-colors shadow-lg"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={!isConnected || isProcessing}
            placeholder={!isConnected ? "Connecting to backend..." : "Ask Sentinel to do something..."}
            className="flex-1 bg-transparent border-none py-4 pl-5 pr-14 text-[15px] focus:outline-none focus:ring-0 disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={!input.trim() || !isConnected || isProcessing}
            className="absolute right-2 p-2 bg-[#47C9FF] hover:bg-[#3bb8eb] disabled:bg-[#333] text-[#111] disabled:text-[#666] rounded-lg transition-colors flex items-center justify-center"
          >
            {isProcessing ? <Square size={18} /> : <Send size={18} className="ml-0.5" />}
          </button>
        </form>
        <div className="mt-3 text-center text-[11px] text-[#666]">
          Sentinel has full access to your local machine. Use with caution.
        </div>
      </footer>
    </div>
  );
}

export default App;
