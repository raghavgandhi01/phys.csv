const LAYERS = [
  { id: 'L1',       label: 'Scope Builder',        sub: 'Defining problem, assumptions, target range' },
  { id: 'L2',       label: 'Mechanism Decomposer',  sub: 'Identifying governing physical principles' },
  { id: 'L3',       label: 'Variable Extractor',    sub: 'Extracting all variables with ranges' },
  { id: 'L4',       label: 'Math Formalizer',       sub: 'Writing explicit computation sequence' },
  { id: 'L5',       label: 'Code Generator',        sub: 'Generating Python compute function' },
  { id: 'CheckC',   label: 'Numeric Validator',     sub: 'Testing function at 7 input points' },
  { id: 'Generate', label: 'Dataset Generator',     sub: 'Sampling features, computing target rows' },
];

function statusColor(status) {
  if (status === 'done')    return 'var(--success)';
  if (status === 'running') return 'var(--accent-blue)';
  if (status === 'failed')  return 'var(--danger)';
  return 'var(--text-muted)';
}

function StatusDot({ status }) {
  return (
    <div style={{
      width: 10, height: 10, borderRadius: '50%', flexShrink: 0,
      background: statusColor(status),
      boxShadow: status === 'running' ? '0 0 10px var(--accent-glow)' : 'none',
      animation: status === 'running' ? 'pulseDot 1s ease infinite' : 'none',
      transition: 'all 0.3s ease',
    }} />
  );
}

export default function ProgressPanel({ layerEvents, isRunning }) {
  if (!isRunning && Object.keys(layerEvents).length === 0) return null;

  return (
    <div className="glass" style={{ padding: '20px 24px' }}>
      <div style={{
        fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase',
        letterSpacing: '0.08em', marginBottom: 16,
      }}>
        Pipeline — {isRunning ? 'Running…' : 'Complete'}
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {LAYERS.map(layer => {
          const ev = layerEvents[layer.id];
          const status = ev?.status ?? 'pending';
          if (status === 'pending' && !isRunning && Object.keys(layerEvents).length === 0) return null;

          return (
            <div key={layer.id} style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
              <StatusDot status={status} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{
                  fontSize: 13, fontWeight: 600,
                  color: statusColor(status),
                  transition: 'color 0.3s',
                  display: 'flex', alignItems: 'center', gap: 6,
                }}>
                  <span style={{ color: 'var(--text-muted)', fontFamily: 'JetBrains Mono, monospace', fontSize: 11 }}>{layer.id}</span>
                  {layer.label}
                  {status === 'done'    && <span style={{ fontSize: 11, color: 'var(--success)' }}>✓</span>}
                  {status === 'failed'  && <span style={{ fontSize: 11, color: 'var(--danger)' }}>✗</span>}
                </div>
                <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 1 }}>{layer.sub}</div>
                {ev?.message && (
                  <div style={{
                    fontSize: 11, marginTop: 3,
                    color: status === 'failed' ? 'var(--danger)' : 'var(--text-dim)',
                    fontFamily: status === 'failed' ? 'inherit' : 'JetBrains Mono, monospace',
                  }}>
                    {ev.message}
                  </div>
                )}
              </div>
              {status !== 'pending' && (
                <div style={{
                  fontSize: 9, padding: '2px 7px', borderRadius: 20, fontWeight: 700,
                  letterSpacing: '0.06em', flexShrink: 0,
                  background: status === 'done'    ? 'rgba(16,185,129,0.15)'  :
                              status === 'running' ? 'rgba(59,130,246,0.2)'   :
                              status === 'failed'  ? 'rgba(239,68,68,0.15)'   : 'transparent',
                  color:      status === 'done'    ? 'var(--success)'         :
                              status === 'running' ? 'var(--accent-blue)'     :
                              status === 'failed'  ? 'var(--danger)'          : 'transparent',
                  border: `1px solid ${
                              status === 'done'    ? 'rgba(16,185,129,0.3)'   :
                              status === 'running' ? 'rgba(59,130,246,0.3)'   :
                              status === 'failed'  ? 'rgba(239,68,68,0.3)'    : 'transparent'
                  }`,
                }}>
                  {status.toUpperCase()}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
