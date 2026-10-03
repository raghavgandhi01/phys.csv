interface Props {
  jobId: string;
}

export default function DownloadSection({ jobId }: Props) {
  return (
    <div className="soft-card p-6 space-y-4">
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div className="flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-canvas-apricot border border-ink/20" />
          <h3 className="text-xs font-mono uppercase tracking-wider text-ink font-semibold">
            Artifact Export &amp; Audit
          </h3>
        </div>
        <span className="text-xs font-mono text-ink-muted">
          Job: <span className="text-ink font-bold">{jobId.slice(0, 8)}</span>
        </span>
      </div>

      <div className="flex flex-wrap gap-3">
        <a
          href={`/api/download/${jobId}/csv`}
          className="btn-primary text-xs font-semibold py-2.5 px-5 inline-flex items-center gap-2 shadow-soft"
        >
          <span>↓</span> Download Clean Dataset (CSV)
        </a>
        <a
          href={`/api/download/${jobId}/report`}
          className="px-4 py-2.5 rounded-full text-xs font-mono font-semibold border border-border bg-card-subtle hover:bg-canvas-cream text-ink inline-flex items-center gap-2 transition-colors"
        >
          <span>↓</span> Audit Report (.txt)
        </a>
      </div>

      <div className="pt-2 text-xs font-mono text-ink-muted space-y-1">
        <p>• CSV contains fully resolved numerical columns with EIV noise partitions.</p>
        <p>• Plaintext audit report includes complete CAS derivation steps and Scikit-Learn validation metrics.</p>
      </div>
    </div>
  );
}
