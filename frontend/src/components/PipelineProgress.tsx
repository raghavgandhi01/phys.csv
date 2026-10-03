import { useEffect } from "react";
import { usePipelineStore, STAGE_ORDER } from "../store/pipelineStore";
import { usePipeline } from "../hooks/usePipeline";
import StageCard from "./StageCard";

interface Props {
  onComplete: () => void;
  onReset?: () => void; // escape hatch from error state
}

export default function PipelineProgress({ onComplete, onReset }: Props) {
  const { jobId, stages, isComplete, error, queuePosition } = usePipelineStore();
  usePipeline(jobId);

  useEffect(() => {
    if (isComplete) {
      const t = setTimeout(onComplete, 1200);
      return () => clearTimeout(t);
    }
  }, [isComplete, onComplete]);

  // Smoothly move the viewport down as each stage passes
  const activeStage =
    STAGE_ORDER.find((s) => stages[s]?.status === "running") ||
    STAGE_ORDER.slice().reverse().find((s) => stages[s]?.status === "done");

  useEffect(() => {
    if (activeStage) {
      const el = document.getElementById(`stage-card-${activeStage}`);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }
  }, [activeStage]);

  return (
    <div className="space-y-4 max-w-2xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div>
          <h2 className="text-base font-bold font-heading text-ink">
            {isComplete ? "Pipeline Verification Complete" : "Executing Symbolic Stages"}
          </h2>
          <p className="text-xs text-ink-muted mt-0.5">
            {isComplete ? "Unfolding results and dataset matrix..." : "Streaming real-time CAS proofs and checks (~45–60s)"}
          </p>
        </div>
        {!isComplete && !error && (
          <div className="flex items-center gap-2 text-xs font-mono text-ink px-2.5 py-1 rounded-full bg-canvas-apricot/30 border border-border">
            <span className="w-2 h-2 bg-amber-500 rounded-full animate-pulse" />
            Live SSE Telemetry
          </div>
        )}
      </div>

      {/* Queue banner */}
      {queuePosition !== null && queuePosition > 0 && (
        <div className="rounded-xl p-4 border border-amber-300 bg-amber-50/70 text-xs font-mono text-amber-900">
          <div className="flex items-center gap-2 font-semibold">
            <span>[QUEUE]</span> Position #{queuePosition} in compute queue
          </div>
          <p className="text-ink-muted text-xs mt-1">
            Prior simulation currently running. Your pipeline will dispatch automatically.
          </p>
        </div>
      )}

      {/* Stage list (LeetCode test-case sequence) */}
      <div className="space-y-2">
        {STAGE_ORDER.map((stage, idx) => (
          <StageCard
            key={stage}
            stage={stage}
            index={idx}
            status={stages[stage]?.status ?? "waiting"}
            message={stages[stage]?.message}
            data={stages[stage]?.data}
          />
        ))}
      </div>

      {/* Success banner */}
      {isComplete && (
        <div className="animate-pop-in rounded-xl p-4 text-center border border-emerald-300 bg-emerald-50 text-xs font-mono text-emerald-800 font-semibold">
          [✓] All 7 physical verification tests passed — compiling dataset view...
        </div>
      )}

      {/* Error state */}
      {error && (
        <div className="rounded-xl p-4 border border-red-300 bg-red-50 text-xs font-mono space-y-2">
          <p className="text-status-error font-bold">[!] Pipeline Execution Halted</p>
          <p className="text-ink-muted">{error}</p>
          {onReset && (
            <button
              onClick={onReset}
              className="btn-ghost text-xs mt-2 px-3 py-1 bg-white border border-border rounded-lg"
            >
              ← Return to Workbench Form
            </button>
          )}
        </div>
      )}
    </div>
  );
}
