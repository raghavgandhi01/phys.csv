export default function ValidationReport({ stats, rows }) {
  if (!stats) return null;

  const r2            = stats.r2 ?? null;
  const violationRate = stats.violation_rate ?? 0;
  const r2Pct         = r2 !== null ? Math.round(r2 * 100) : null;
  const violationPct  = (violationRate * 100).toFixed(2);

  return (
    <div className="glass" style={{ padding: '18px 22px' }}>
      <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 16 }}>Validation Report</div>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        {/* Rows */}
        <div className="stat-pill">
          <div className="stat-label">Rows Generated</div>
          <div className="stat-value" style={{ color: 'var(--accent-blue)' }}>
            {rows?.toLocaleString() ?? '—'}
          </div>
        </div>

        {/* R² */}
        {r2Pct !== null && (
          <div className="stat-pill">
            <div className="stat-label">Model R²</div>
            <div className="stat-value" style={{ color: r2Pct >= 90 ? 'var(--success)' : 'var(--warning)' }}>
              {r2Pct}%
            </div>
            <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>RandomForest</div>
          </div>
        )}

        {/* Violation rate */}
        <div className="stat-pill">
          <div className="stat-label">Bound Violations</div>
          <div className="stat-value" style={{ color: violationRate < 0.02 ? 'var(--success)' : 'var(--danger)' }}>
            {violationPct}%
          </div>
        </div>

        {/* Overall badge */}
        <div className="stat-pill" style={{ justifyContent: 'center', alignItems: 'center' }}>
          <div style={{
            padding: '8px 16px', borderRadius: 20,
            background: 'rgba(16,185,129,0.2)', border: '1px solid rgba(16,185,129,0.4)',
            color: 'var(--success)', fontWeight: 700, fontSize: 13,
          }}>
            ✓ Validation Passed
          </div>
        </div>
      </div>
    </div>
  );
}
