import { useEffect } from "react";
import { useHistoryStore, HistoryRecord } from "../store/historyStore";
import { usePipelineStore } from "../store/pipelineStore";

interface Props {
  onLoadHistory: (record: HistoryRecord) => void;
}

export default function HistoryDrawer({ onLoadHistory }: Props) {
  const { history, isSidebarOpen: isDrawerOpen, setSidebarOpen: setDrawerOpen, removeRecord, clearHistory } = useHistoryStore();
  const { loadSnapshot } = usePipelineStore();

  // Close drawer on Escape key
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && isDrawerOpen) {
        setDrawerOpen(false);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isDrawerOpen, setDrawerOpen]);

  if (!isDrawerOpen) return null;

  function handleSelect(record: HistoryRecord) {
    loadSnapshot({
      jobId: record.id,
      formula: record.formula,
      validateResult: record.validateResult,
      datasetPreview: record.datasetPreview,
    });
    onLoadHistory(record);
    setDrawerOpen(false);
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end animate-in fade-in duration-200">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-ink/30 backdrop-blur-xs transition-opacity"
        onClick={() => setDrawerOpen(false)}
      />

      {/* Drawer Panel */}
      <div className="relative w-full max-w-md bg-[#FFFDF9] border-l border-border h-full shadow-2xl flex flex-col z-10 animate-in slide-in-from-right duration-300">
        {/* Drawer Header */}
        <div className="p-5 border-b border-border flex items-center justify-between bg-card-subtle">
          <div className="flex items-center gap-2.5">
            <span className="w-2.5 h-2.5 rounded-full bg-canvas-apricot border border-ink/20" />
            <h2 className="font-heading font-bold text-base text-ink">
              Experiment History
            </h2>
            <span className="px-2 py-0.5 rounded-full text-xs font-mono font-medium bg-canvas-apricot/30 text-ink border border-border">
              {history.length}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {history.length > 0 && (
              <button
                onClick={clearHistory}
                className="text-xs font-mono text-ink-muted hover:text-red-700 px-2.5 py-1 rounded hover:bg-red-50 transition-colors"
                title="Clear all saved history"
              >
                Clear All
              </button>
            )}
            <button
              onClick={() => setDrawerOpen(false)}
              className="w-8 h-8 rounded-full flex items-center justify-center text-ink-muted hover:text-ink hover:bg-canvas-cream transition-colors text-sm"
              aria-label="Close history drawer"
            >
              ✕
            </button>
          </div>
        </div>

        {/* Drawer Body / History List */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {history.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center p-8 space-y-3">
              <div className="w-12 h-12 rounded-2xl bg-canvas-apricot/20 border border-border flex items-center justify-center text-ink text-xl">
                ⏱
              </div>
              <p className="font-heading font-semibold text-sm text-ink">
                No Saved Experiments Yet
              </p>
              <p className="text-xs text-ink-muted max-w-xs leading-relaxed">
                Every time you run a simulation on the workbench, your equations, $R^2$ validation, and data preview will be saved here permanently.
              </p>
            </div>
          ) : (
            history.map((item) => {
              const dateStr = new Date(item.timestamp).toLocaleDateString(undefined, {
                month: "short",
                day: "numeric",
                hour: "2-digit",
                minute: "2-digit",
              });
              const r2Display =
                typeof item.rf_r2 === "number" ? `R² = ${item.rf_r2.toFixed(3)}` : "Verified";

              return (
                <div
                  key={item.id}
                  className="soft-card p-4 hover:border-canvas-apricot hover:shadow-soft transition-all group relative cursor-pointer"
                  onClick={() => handleSelect(item)}
                >
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <span className="text-[11px] font-mono text-ink-muted">
                      {dateStr}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold ${
                          item.passed
                            ? "bg-emerald-100 text-emerald-900 border border-emerald-300"
                            : "bg-red-100 text-red-900 border border-red-300"
                        }`}
                      >
                        {item.passed ? `✓ ${r2Display}` : "Failed"}
                      </span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          removeRecord(item.id);
                        }}
                        className="text-ink-muted/50 hover:text-red-600 p-1 rounded hover:bg-red-50 text-xs transition-colors"
                        title="Delete record"
                      >
                        ✕
                      </button>
                    </div>
                  </div>

                  <p className="text-xs text-ink font-medium line-clamp-2 leading-relaxed mb-3">
                    {item.scenario || "Untitled physical scenario"}
                  </p>

                  <div className="flex items-center justify-between pt-2 border-t border-border/40 text-[11px] font-mono text-ink-muted">
                    <span>
                      Target: <strong className="text-ink">{item.target}</strong> · {item.samples.toLocaleString()} rows
                    </span>
                    <span className="text-amber-800 font-semibold group-hover:translate-x-0.5 transition-transform">
                      Replay →
                    </span>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Drawer Footer */}
        <div className="p-3.5 border-t border-border bg-card-subtle text-center text-[11px] font-mono text-ink-muted">
          Persisted locally in browser · Survives restarts
        </div>
      </div>
    </div>
  );
}
