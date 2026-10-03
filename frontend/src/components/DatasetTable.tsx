import type { DatasetPreview } from "../store/pipelineStore";

interface Props {
  preview: DatasetPreview;
  totalRows?: number;
}

function fmt(v: unknown): string {
  if (typeof v === "number") {
    return Number.isInteger(v) ? String(v) : v.toFixed(4);
  }
  return String(v ?? "");
}

function renderColumnBadge(col: string) {
  if (col.endsWith("_true")) {
    return (
      <span className="ml-2 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-emerald-100 text-emerald-800 border border-emerald-300">
        TRUE
      </span>
    );
  }
  if (col.endsWith("_measured")) {
    return (
      <span className="ml-2 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-100 text-amber-800 border border-amber-300">
        EIV
      </span>
    );
  }
  if (col.endsWith("_derived")) {
    return (
      <span className="ml-2 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-purple-100 text-purple-800 border border-purple-300">
        DERIVED
      </span>
    );
  }
  return null;
}

export default function DatasetTable({ preview, totalRows }: Props) {
  return (
    <div className="soft-card overflow-hidden">
      {/* Table Header */}
      <div className="px-6 py-4 flex items-center justify-between border-b border-border bg-card-subtle">
        <div className="flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-canvas-apricot border border-ink/20" />
          <h3 className="text-xs font-mono uppercase tracking-wider text-ink font-semibold">
            Dataset Matrix Preview
          </h3>
        </div>
        {totalRows && (
          <span className="px-2.5 py-0.5 rounded-md text-xs font-mono text-ink font-semibold bg-canvas-apricot/30 border border-border">
            {totalRows.toLocaleString()} Generated Rows
          </span>
        )}
      </div>

      {/* Table Scroll Area */}
      <div className="overflow-x-auto">
        <table className="w-full text-xs font-mono border-collapse">
          <thead>
            <tr className="border-b border-border bg-card-subtle/80">
              <th className="px-4 py-2.5 text-left text-[11px] font-bold text-ink-muted uppercase tracking-wider w-12">
                #
              </th>
              {preview.columns.map((col) => (
                <th
                  key={col}
                  className="px-4 py-2.5 text-right text-[11px] font-bold text-ink uppercase tracking-wider whitespace-nowrap border-l border-border/40"
                >
                  <span className="inline-flex items-center">
                    {col}
                    {renderColumnBadge(col)}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {preview.rows.map((row, i) => (
              <tr
                key={i}
                className="border-b border-border/40 even:bg-card-subtle/30 odd:bg-white hover:bg-canvas-cream/80 transition-colors"
              >
                <td className="px-4 py-2 text-left text-[10px] text-ink-muted/70 font-mono">
                  {i + 1}
                </td>
                {(row as unknown[]).map((cell, j) => (
                  <td
                    key={j}
                    className="px-4 py-2 text-right text-ink font-mono tabular-nums whitespace-nowrap border-l border-border/30"
                  >
                    {fmt(cell)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Footer */}
      <div className="px-6 py-2.5 border-t border-border bg-card-subtle flex items-center justify-between text-xs text-ink-muted font-mono">
        <span>
          Showing top {preview.rows.length} rows{totalRows ? ` of ${totalRows.toLocaleString()} samples` : ""}
        </span>
        <span>{preview.columns.length} columns (EIV-instrumented)</span>
      </div>
    </div>
  );
}
