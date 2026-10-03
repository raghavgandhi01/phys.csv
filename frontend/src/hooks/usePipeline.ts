import { useEffect, useRef } from "react";
import { usePipelineStore } from "../store/pipelineStore";

export function usePipeline(jobId: string | null) {
  const {
    updateStage, setFormula, setValidateResult,
    setDatasetPreview, setError, setComplete, setQueuePosition,
  } = usePipelineStore();
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!jobId) return;
    esRef.current?.close();

    const es = new EventSource(`/api/stream/${jobId}`);
    esRef.current = es;

    es.onmessage = (e) => {
      let event: Record<string, unknown>;
      try { event = JSON.parse(e.data); }
      catch { return; }

      const type = event.event as string;

      if (type === "queued") {
        setQueuePosition(event.position as number);
      } else if (type === "status" && (event.status as string) === "running") {
        setQueuePosition(null);
      } else if (type === "stage_start") {
        updateStage(event.stage as string, {
          status: "running",
          message: (event.message as string) ?? undefined,
        });
      } else if (type === "stage_done") {
        updateStage(event.stage as string, {
          status: "done",
          data: (event.data as Record<string, unknown>) ?? undefined,
        });
      } else if (type === "formula_ready") {
        const d = event.data as Record<string, unknown>;
        setFormula({
          expression: d.expression as string,
          latex:      d.latex as string,
          target:     d.target as string,
          ideal_expr: d.ideal_expr as string | undefined,
          features:   d.features as string[],
          corrections: d.corrections as [],
          feature_ranges: d.feature_ranges as Record<string, [number, number]> | undefined,
        });
        updateStage("formula", { status: "done" });
      } else if (type === "validate_done") {
        const d = event.data as Record<string, unknown>;
        setValidateResult({
          passed:            d.passed as boolean,
          verification_tier: d.verification_tier as string | undefined,
          tier_name:         d.tier_name as string | undefined,
          tier_desc:         d.tier_desc as string | undefined,
          level1_passed:     d.level1_passed as boolean | undefined,
          level2_passed:     d.level2_passed as boolean | undefined,
          level3_passed:     d.level3_passed as boolean | undefined,
          rf_r2:             d.rf_r2 as number ?? null,
          lr_r2:             d.lr_r2 as number ?? null,
          cv:                d.cv as number ?? null,
          top_feature:       d.top_feature as string ?? null,
          top_corr:          d.top_corr as number ?? null,
          issues:            d.issues as string[] ?? null,
          target_min:        d.target_min as number | undefined,
          target_max:        d.target_max as number | undefined,
          target_mean:       d.target_mean as number | undefined,
          num_rows:          d.num_rows as number | undefined,
        });
        updateStage("validate", { status: "done" });
      } else if (type === "dataset_preview") {
        const d = event.data as Record<string, unknown>;
        setDatasetPreview({
          columns: d.columns as string[],
          rows:    d.rows as unknown[][],
        });
      } else if (type === "complete") {
        setComplete();
        es.close();
      } else if (type === "error") {
        setError((event.message as string) ?? "Unknown error");
        es.close();
      }
    };

    es.onerror = () => {
      // When the server closes the connection after emitting "complete",
      // the browser fires onerror. Guard: if already complete, silently close.
      if (usePipelineStore.getState().isComplete) {
        es.close();
        return;
      }
      setError("Connection to pipeline lost. Please try again.");
      es.close();
    };

    return () => es.close();
  }, [jobId]);
}
