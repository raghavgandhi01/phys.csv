import { useEffect, useRef } from 'react';

// ── Typing indicator ──────────────────────────────────────────────────────────
function TypingIndicator() {
  return (
    <div className="bubble-assistant" style={{ display: 'flex', gap: 5, alignItems: 'center', padding: '14px 18px' }}>
      <span className="typing-dot" />
      <span className="typing-dot" />
      <span className="typing-dot" />
    </div>
  );
}

// ── Individual message bubble ─────────────────────────────────────────────────
function Message({ msg }) {
  const isUser = msg.role === 'user';
  return (
    <div style={{ display: 'flex', justifyContent: isUser ? 'flex-end' : 'flex-start' }}>
      {!isUser && (
        <div style={{
          width: 28, height: 28, borderRadius: '50%', flexShrink: 0, marginRight: 8, marginTop: 2,
          background: 'linear-gradient(135deg, #3b82f6, #06b6d4)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: 12, fontWeight: 700, color: 'white',
        }}>Φ</div>
      )}
      <div className={isUser ? 'bubble-user' : 'bubble-assistant'}>
        {msg.content.split('\n').map((line, i) => (
          <span key={i}>{line}{i < msg.content.split('\n').length - 1 && <br />}</span>
        ))}
      </div>
    </div>
  );
}

// ── Main ChatPanel ────────────────────────────────────────────────────────────
export default function ChatPanel({ messages, isLoading, input, setInput, onSend }) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  function handleKey(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (input.trim() && !isLoading) onSend();
    }
  }

  return (
    <div className="glass" style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
      {/* Header */}
      <div style={{
        padding: '16px 20px', borderBottom: '1px solid var(--border-glass)',
        display: 'flex', alignItems: 'center', gap: 10,
      }}>
        <div style={{
          width: 36, height: 36, borderRadius: '50%',
          background: 'linear-gradient(135deg, #3b82f6, #06b6d4)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: 16, fontWeight: 700, boxShadow: '0 0 15px rgba(59,130,246,0.5)',
        }}>Φ</div>
        <div>
          <div style={{ fontWeight: 600, fontSize: 14 }}>phys.csv Assistant</div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Powered by Gemini 2.0 Flash</div>
        </div>
        <div style={{
          marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 5,
          fontSize: 11, color: 'var(--success)',
        }}>
          <div style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--success)', animation: 'pulseDot 2s ease infinite' }} />
          Online
        </div>
      </div>

      {/* Messages */}
      <div style={{
        flex: 1, overflowY: 'auto', padding: '16px 20px',
        display: 'flex', flexDirection: 'column', gap: 12,
      }}>
        {messages.length === 0 && (
          <div style={{ textAlign: 'center', color: 'var(--text-muted)', marginTop: 40 }}>
            <div style={{ fontSize: 40, marginBottom: 12 }}>⚛️</div>
            <div style={{ fontSize: 15, fontWeight: 500, color: 'var(--text-dim)' }}>Describe your physics scenario</div>
            <div style={{ fontSize: 13, marginTop: 6 }}>I'll ask clarifying questions, then generate your dataset</div>
          </div>
        )}
        {messages.map((msg, i) => <Message key={i} msg={msg} />)}
        {isLoading && <TypingIndicator />}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div style={{ padding: '12px 16px', borderTop: '1px solid var(--border-glass)' }}>
        <div style={{ display: 'flex', gap: 8, alignItems: 'flex-end' }}>
          <textarea
            id="chat-input"
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKey}
            placeholder="Describe a physics scenario… (Enter to send)"
            disabled={isLoading}
            rows={2}
            style={{
              flex: 1, background: 'rgba(255,255,255,0.05)', border: '1px solid var(--border-glass)',
              borderRadius: 10, padding: '10px 14px', color: 'var(--text-primary)',
              fontFamily: 'inherit', fontSize: 14, resize: 'none', outline: 'none',
              lineHeight: 1.5, transition: 'border-color 0.2s',
            }}
            onFocus={e => e.target.style.borderColor = 'var(--accent-blue)'}
            onBlur={e => e.target.style.borderColor = 'var(--border-glass)'}
          />
          <button
            id="send-btn"
            className="btn-primary"
            onClick={onSend}
            disabled={!input.trim() || isLoading}
            style={{ padding: '10px 16px', alignSelf: 'flex-end' }}
          >
            <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
}
