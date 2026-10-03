import { useHistoryStore } from "../store/historyStore";

export default function Header() {
  const { history, toggleSidebar, isSidebarOpen } = useHistoryStore();

  return (
    <header className="border-b border-border bg-[#FFFDF9]/80 backdrop-blur-md sticky top-0 z-40">
      <div className="max-w-7xl mx-auto px-4 md:px-8 h-16 flex items-center justify-between">
        {/* Left: Sidebar Toggle (only visible when sidebar is closed) + Brand */}
        <div className="flex items-center gap-3">
          {!isSidebarOpen && (
            <button
              onClick={toggleSidebar}
              className="p-2 rounded-xl text-ink bg-card-subtle hover:bg-canvas-cream border border-border transition-all shadow-xs"
              title="Open sidebar"
              aria-label="Open sidebar"
            >
              <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                <line x1="9" y1="3" x2="9" y2="21" />
              </svg>
            </button>
          )}

          <span className="font-heading font-extrabold text-xl tracking-tight text-ink">
            phys.csv
          </span>
          <span className="hidden sm:inline-block px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-canvas-apricot/30 text-ink border border-border">
            Physics Dataset Generator
          </span>
        </div>

        {/* Right: Clean Engine Status Indicator */}
        <div className="flex items-center gap-2 text-xs font-mono text-ink-muted">
          <span className="w-2 h-2 rounded-full bg-emerald-600 animate-pulse" />
          <span className="hidden sm:inline">Engine Active</span>
        </div>
      </div>
    </header>
  );
}
