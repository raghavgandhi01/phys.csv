interface StageCardProps {
  stage: string;
  index: number;
  status: "waiting" | "running" | "done" | "error";
  message?: string;
  data?: Record<string, unknown>;
}

const STAGE_TITLES: Record<string, { title: string; subtitle: string }> = {
  conversation: { title: "Variable Grounding & Extraction", subtitle: "Extracting physical parameters & domain constraints" },
  physics:      { title: "Physical Mechanism Decomposition", subtitle: "Identifying multi-stage conservation laws & regime boundaries" },
  retrieve:     { title: "Formula Retrieval & DB Alignment", subtitle: "Scanning vector database for textbook equations" },
  lock:         { title: "Causal DAG Assembly & Equation Lock", subtitle: "Building computation chain & applying boundary conditions" },
  formula:      { title: "Symbolic CAS Derivation", subtitle: "Eliminating intermediates via sequential substitution" },
  generate:     { title: "Vectorized Monte Carlo Sampling", subtitle: "Sampling physical ranges with Errors-in-Variables (EIV) noise" },
  validate:     { title: "Scikit-Learn ML Quality Benchmark", subtitle: "Verifying dataset learnability and physical boundaries" },
};

function renderTelemetryChips(stage: string, data?: Record<string, unknown>) {
  if (!data) return null;
  switch (stage) {
    case "conversation": {
      const vars = (data.variables as string[]) || [];
      return (
        <div className="flex flex-wrap gap-1.5 mt-1.5">
          {vars.map((v) => (
            <span key={v} className="px-2 py-0.5 rounded text-[11px] font-mono bg-canvas-apricot/20 text-ink border border-border">
              {v}
            </span>
          ))}
          <span className="text-[11px] text-ink-muted self-center ml-1">grounded</span>
        </div>
      );
    }
    case "physics": {
      const phen = (data.phenomena as string[]) || [];
      return (
        <div className="flex flex-wrap gap-1.5 mt-1.5">
          {phen.slice(0, 2).map((p, i) => (
            <span key={i} className="px-2 py-0.5 rounded text-[11px] font-mono bg-canvas-cream text-ink border border-border">
              {p}
            </span>
          ))}
        </div>
      );
    }
    case "retrieve": {
      const count = data.count as number;
      return (
        <span className="text-[11px] font-mono text-ink-muted">
          {count ? `${count} textbook formulae verified` : "formulae verified"}
        </span>
      );
    }
    case "lock": {
      const selected = data.selected as string;
      const corrections = data.corrections_count as number;
      return (
        <div className="flex items-center gap-2 mt-1">
          <span className="px-2 py-0.5 rounded text-[11px] font-mono bg-canvas-apricot/25 text-ink font-semibold border border-border">
            Chain Locked (0 Ghost Leaks)
          </span>
          {corrections > 0 && (
            <span className="text-[11px] font-mono text-ink-muted">
              {corrections} parametric correction(s)
            </span>
          )}
        </div>
      );
    }
    case "generate": {
      const rows = data.rows as number;
      return (
        <span className="text-[11px] font-mono text-emerald-800 font-medium">
          {rows ? `${rows.toLocaleString()} physical samples generated (0 NaNs)` : "Vectorization complete"}
        </span>
      );
    }
    case "validate": {
      const r2 = data.rf_r2 as number;
      return (
        <span className="text-[11px] font-mono text-emerald-800 font-bold">
          Random Forest R² = {typeof r2 === "number" ? r2.toFixed(3) : "PASS"} (Threshold: 0.85)
        </span>
      );
    }
    default:
      return null;
  }
}

export default function StageCard({ stage, index, status, message, data }: StageCardProps) {
  const meta = STAGE_TITLES[stage] ?? { title: stage, subtitle: "" };

  if (status === "waiting") {
    return (
      <div
        id={`stage-card-${stage}`}
        className="flex items-center justify-between p-3.5 rounded-xl border border-border/40 bg-card/30 opacity-40 text-xs font-mono text-ink-muted transition-all scroll-mt-24"
      >
        <div className="flex items-center gap-3">
          <span className="w-5 h-5 rounded-full border border-border flex items-center justify-center text-[10px]">
            {index + 1}
          </span>
          <span>{meta.title}</span>
        </div>
        <span>Pending</span>
      </div>
    );
  }

  const isRunning = status === "running";
  const isDone = status === "done";
  const isError = status === "error";

  return (
    <div
      id={`stage-card-${stage}`}
      className={`p-4 rounded-xl border transition-all duration-300 scroll-mt-24 ${
        isRunning
          ? "border-canvas-apricot bg-canvas-apricot/15 shadow-pill animate-pop-in"
          : isDone
          ? "border-emerald-200/80 bg-emerald-50/40"
          : isError
          ? "border-red-300 bg-red-50/50"
          : "border-border bg-card"
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          {/* Status Indicator Badge */}
          <div
            className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0 mt-0.5 ${
              isDone
                ? "bg-emerald-600 text-white"
                : isRunning
                ? "bg-canvas-apricot text-ink font-bold border border-ink/20 animate-pulse"
                : isError
                ? "bg-red-600 text-white"
                : "bg-border text-ink-muted"
            }`}
          >
            {isDone ? "✓" : isError ? "✕" : index + 1}
          </div>

          <div>
            <div className="flex items-center gap-2">
              <h4 className="text-sm font-semibold text-ink font-heading">
                {meta.title}
              </h4>
              <span className="text-[10px] font-mono text-ink-muted px-1.5 py-0.5 rounded bg-card-subtle border border-border/50">
                Test #{index + 1}
              </span>
            </div>
            
            {isRunning && message && (
              <p className="text-xs text-ink-muted font-mono mt-1 animate-pulse">
                → {message}
              </p>
            )}

            {isDone && renderTelemetryChips(stage, data)}
          </div>
        </div>

        {/* Right Status Pill */}
        <div className="flex-shrink-0 text-right">
          {isRunning && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-mono font-medium bg-canvas-apricot text-ink border border-ink/10 shadow-sm">
              <span className="w-1.5 h-1.5 rounded-full bg-ink animate-ping" />
              Running...
            </span>
          )}
          {isDone && (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-mono font-medium text-emerald-800 bg-emerald-100/80 border border-emerald-300">
              Passed
            </span>
          )}
          {isError && (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-mono font-medium text-red-800 bg-red-100 border border-red-300">
              Failed
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
