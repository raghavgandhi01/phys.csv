export default function DownloadButton({ csv, filename = 'physigen_dataset.csv' }) {
  if (!csv) return null;

  function handleDownload() {
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url  = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href     = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  }

  const rowCount = csv.split('\n').length - 2; // exclude header + trailing newline

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
      <button
        id="download-btn"
        className="btn-primary"
        onClick={handleDownload}
        style={{
          fontSize: 15, padding: '13px 32px',
          background: 'linear-gradient(135deg, #10b981, #06b6d4)',
          boxShadow: '0 0 30px rgba(16,185,129,0.35)',
        }}
      >
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
        </svg>
        Download CSV
      </button>
      <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
        {rowCount.toLocaleString()} rows · {(new Blob([csv]).size / 1024).toFixed(1)} KB
      </div>
    </div>
  );
}
