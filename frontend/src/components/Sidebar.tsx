import { useHistoryStore, HistoryRecord } from "../store/historyStore";
import { usePipelineStore } from "../store/pipelineStore";

interface Props {
  onSelectRecord: (record: HistoryRecord) => void;
  onNewSimulation: () => void;
}

export default function Sidebar({ onSelectRecord, onNewSimulation }: Props) {
  const { history, isSidebarOpen, setSidebarOpen, removeRecord } = useHistoryStore();
  const { loadSnapshot, jobId } = usePipelineStore();

  function handleSelect(record: HistoryRecord) {
    loadSnapshot({
      jobId: record.id,
      formula: record.formula,
      validateResult: record.validateResult,
      datasetPreview: record.datasetPreview,
    });
    onSelectRecord(record);
  }

  return (
    <aside
      className={`transition-all duration-300 ease-in-out overflow-hidden flex-shrink-0 bg-[#FEF3DB] border-r border-[#E8CCA2]/70 h-full z-30 flex flex-col select-none ${
        isSidebarOpen ? "w-64" : "w-0 border-r-0"
      }`}
    >
      <div className="w-64 h-full flex flex-col justify-between p-5 overflow-y-auto">
        {/* Top: Brand & Collapse */}
        <div className="space-y-6">
          <div className="flex items-center justify-between pt-1">
            <h1 className="font-heading font-extrabold text-2xl tracking-tight text-ink">
              phys.csv
            </h1>
            <button
              onClick={() => setSidebarOpen(false)}
              className="p-1.5 rounded-lg hover:bg-card-subtle text-ink-muted hover:text-ink transition-colors"
              title="Close sidebar"
              aria-label="Close sidebar"
            >
              <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                <line x1="9" y1="3" x2="9" y2="21" />
              </svg>
            </button>
          </div>

          {/* Navigation Items (Exact Swiss-Linear Layout) */}
          <nav className="space-y-1 text-[15px] font-medium text-ink">
            {/* Dashboard / Workbench */}
            <button
              onClick={onNewSimulation}
              className="w-full flex items-center gap-3.5 px-3 py-2.5 rounded-xl hover:bg-card-subtle text-ink-muted hover:text-ink transition-colors text-left"
            >
              <svg className="w-5 h-5 flex-shrink-0 fill-current" viewBox="0 0 24 24">
                <rect x="3" y="3" width="8" height="8" rx="1.5" />
                <rect x="13" y="3" width="8" height="8" rx="1.5" />
                <rect x="3" y="13" width="8" height="8" rx="1.5" />
                <rect x="13" y="13" width="8" height="8" rx="1.5" />
              </svg>
              <span>Dashboard</span>
            </button>

            {/* Projects / New */}
            <button
              onClick={onNewSimulation}
              className="w-full flex items-center gap-3.5 px-3 py-2.5 rounded-xl hover:bg-card-subtle text-ink-muted hover:text-ink transition-colors text-left"
            >
              <svg className="w-5 h-5 flex-shrink-0 stroke-current fill-none" strokeWidth="2" viewBox="0 0 24 24">
                <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
              </svg>
              <span>Projects</span>
            </button>

            {/* Simulations (with recent history list) */}
            <div className="space-y-1">
              <div className="flex items-center justify-between px-3 py-2.5 rounded-xl bg-card-subtle font-semibold text-ink border border-border/60">
                <div className="flex items-center gap-3.5">
                  <svg className="w-5 h-5 flex-shrink-0 fill-current text-ink" viewBox="0 0 24 24">
                    <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" />
                  </svg>
                  <span>Simulations</span>
                </div>
                {history.length > 0 && (
                  <span className="text-xs font-mono font-bold px-1.5 py-0.5 rounded-full bg-canvas-apricot/40 text-ink">
                    {history.length}
                  </span>
                )}
              </div>

              {/* Recent Conversations / Experiments List (ChatGPT style) */}
              <div className="pl-4 pr-1 py-1 space-y-0.5 max-h-56 overflow-y-auto">
                {history.length === 0 ? (
                  <p className="px-3 py-2 text-xs text-ink-muted/80 italic font-mono">
                    No recent runs yet
                  </p>
                ) : (
                  history.map((item) => {
                    const isCurrent = jobId === item.id;
                    return (
                      <div
                        key={item.id}
                        onClick={() => handleSelect(item)}
                        className={`group flex items-center justify-between px-3 py-2 rounded-lg text-xs transition-all cursor-pointer ${
                          isCurrent
                            ? "bg-canvas-apricot/30 font-bold text-ink border border-canvas-apricot/50"
                            : "text-ink/80 hover:bg-card-subtle hover:text-ink"
                        }`}
                      >
                        <span className="truncate pr-2" title={item.scenario}>
                          {item.scenario || "Untitled Simulation"}
                        </span>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            removeRecord(item.id);
                          }}
                          className="opacity-0 group-hover:opacity-100 text-ink-muted hover:text-red-700 text-xs px-1 transition-opacity"
                          title="Delete"
                        >
                          ✕
                        </button>
                      </div>
                    );
                  })
                )}
              </div>
            </div>

            {/* Data */}
            <button
              onClick={() => {
                const el = document.getElementById("dataset-table-section");
                el?.scrollIntoView({ behavior: "smooth" });
              }}
              className="w-full flex items-center gap-3.5 px-3 py-2.5 rounded-xl hover:bg-card-subtle text-ink-muted hover:text-ink transition-colors text-left"
            >
              <svg className="w-5 h-5 flex-shrink-0 stroke-current fill-none" strokeWidth="2" viewBox="0 0 24 24">
                <ellipse cx="12" cy="5" rx="9" ry="3" />
                <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" />
                <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
              </svg>
              <span>Data</span>
            </button>

            {/* Exports */}
            <button
              onClick={() => {
                const el = document.getElementById("download-section");
                el?.scrollIntoView({ behavior: "smooth" });
              }}
              className="w-full flex items-center gap-3.5 px-3 py-2.5 rounded-xl hover:bg-card-subtle text-ink-muted hover:text-ink transition-colors text-left"
            >
              <svg className="w-5 h-5 flex-shrink-0 stroke-current fill-none" strokeWidth="2" viewBox="0 0 24 24">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="17 8 12 3 7 8" />
                <line x1="12" y1="3" x2="12" y2="15" />
              </svg>
              <span>Exports</span>
            </button>

            {/* Settings */}
            <div className="w-full flex items-center gap-3.5 px-3 py-2.5 rounded-xl hover:bg-card-subtle text-ink-muted hover:text-ink transition-colors text-left">
              <svg className="w-5 h-5 flex-shrink-0 stroke-current fill-none" strokeWidth="2" viewBox="0 0 24 24">
                <circle cx="12" cy="12" r="3" />
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
              </svg>
              <span>Settings</span>
            </div>
          </nav>
        </div>

        {/* Bottom: Subtle System Status */}
        <div className="pt-4 border-t border-border/60 text-[11px] font-mono text-ink-muted/80 flex items-center justify-between">
          <span>Engine v1.0 CAS</span>
          <span className="flex items-center gap-1.5 text-emerald-900 font-semibold">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-600 animate-pulse" />
            Online
          </span>
        </div>
      </div>
    </aside>
  );
}
