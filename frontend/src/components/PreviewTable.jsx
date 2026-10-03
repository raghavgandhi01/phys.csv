export default function PreviewTable({ preview, features, target }) {
  if (!preview || preview.length === 0) return null;

  const columns = Object.keys(preview[0]);

  return (
    <div className="glass" style={{ overflow: 'hidden' }}>
      <div style={{
        padding: '14px 20px', borderBottom: '1px solid var(--border-glass)',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
      }}>
        <div>
          <div style={{ fontWeight: 600, fontSize: 14 }}>Dataset Preview</div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>First 10 rows</div>
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          {features?.map(f => (
            <span key={f} style={{
              fontSize: 10, padding: '3px 8px', borderRadius: 20,
              background: 'rgba(59,130,246,0.15)', color: 'var(--accent-blue)',
              border: '1px solid rgba(59,130,246,0.25)', fontFamily: 'JetBrains Mono, monospace',
            }}>{f}</span>
          ))}
          {target && (
            <span style={{
              fontSize: 10, padding: '3px 8px', borderRadius: 20,
              background: 'rgba(6,182,212,0.15)', color: 'var(--accent-cyan)',
              border: '1px solid rgba(6,182,212,0.25)', fontFamily: 'JetBrains Mono, monospace',
            }}>→ {target}</span>
          )}
        </div>
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table className="data-table">
          <thead>
            <tr>
              {columns.map(col => (
                <th key={col} style={{ color: col === target ? 'var(--accent-cyan)' : 'var(--accent-blue)' }}>
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {preview.map((row, i) => (
              <tr key={i}>
                {columns.map(col => (
                  <td key={col} style={{ color: col === target ? 'var(--accent-cyan)' : 'var(--text-dim)' }}>
                    {typeof row[col] === 'number' ? row[col].toFixed(4) : row[col]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
