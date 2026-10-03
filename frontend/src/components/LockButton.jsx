export default function LockButton({ onLock, isLocked, isGenerating, canLock }) {
  if (isLocked) return null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
      {!canLock && (
        <div style={{ fontSize: 12, color: 'var(--text-muted)', textAlign: 'center' }}>
          Answer all questions to unlock dataset generation
        </div>
      )}
      <button
        id="lock-btn"
        className="btn-primary"
        onClick={onLock}
        disabled={!canLock || isGenerating}
        style={{
          fontSize: 15, padding: '13px 32px',
          background: canLock
            ? 'linear-gradient(135deg, #3b82f6, #06b6d4)'
            : 'rgba(255,255,255,0.1)',
          boxShadow: canLock ? '0 0 30px rgba(59,130,246,0.4)' : 'none',
        }}
      >
        {isGenerating ? (
          <>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} style={{ animation: 'spin 1s linear infinite' }}>
              <path strokeLinecap="round" d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83" />
            </svg>
            Generating…
          </>
        ) : (
          <>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
              <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
              <path strokeLinecap="round" d="M7 11V7a5 5 0 0 1 10 0v4" />
            </svg>
            Lock & Generate Dataset
          </>
        )}
      </button>
      <style>{`@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }`}</style>
    </div>
  );
}
