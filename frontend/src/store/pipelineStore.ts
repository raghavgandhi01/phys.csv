import { create } from "zustand";

export interface Correction {
  name?: string;
  form: string;
  removes_approximation?: string;
  direction?: string;
}

export interface ValidateResult {
  passed: boolean;
  verification_tier?: string;
  tier_name?: string;
  tier_desc?: string;
  level1_passed?: boolean;
  level2_passed?: boolean;
  level3_passed?: boolean;
  rf_r2: number | null;
  lr_r2: number | null;
  cv: number | null;
  top_feature: string | null;
  top_corr: number | null;
  issues: string[] | null;
  target_min?: number;
  target_max?: number;
  target_mean?: number;
  num_rows?: number;       // actual generated row count from backend
}

export interface StageState {
  status: "waiting" | "running" | "done" | "error";
  message?: string;
  data?: Record<string, unknown>;
}

export interface FormulaModel {
  expression: string;
  latex: string;
  target: string;
  ideal_expr?: string;
  features: string[];
  corrections: Correction[];
  feature_ranges?: Record<string, [number, number]>;
}

export interface DatasetPreview {
  columns: string[];
  rows: unknown[][];
}

export const STAGE_ORDER = [
  "conversation","physics","retrieve","lock","formula","generate","validate",
] as const;
export type StageName = (typeof STAGE_ORDER)[number];

interface PipelineStore {
  jobId: string | null;
  queuePosition: number | null;
  stages: Record<string, StageState>;
  formula: FormulaModel | null;
  validateResult: ValidateResult | null;
  datasetPreview: DatasetPreview | null;
  error: string | null;
  isComplete: boolean;
  setJobId: (id: string) => void;
  setQueuePosition: (pos: number | null) => void;
  updateStage: (stage: string, s: StageState) => void;
  setFormula: (f: FormulaModel | null) => void;
  setValidateResult: (r: ValidateResult | null) => void;
  setDatasetPreview: (d: DatasetPreview | null) => void;
  setError: (e: string | null) => void;
  setComplete: () => void;
  loadSnapshot: (snapshot: {
    jobId?: string;
    formula: FormulaModel | null;
    validateResult: ValidateResult | null;
    datasetPreview: DatasetPreview | null;
  }) => void;
  reset: () => void;
}

const initStages = (): Record<string, StageState> =>
  Object.fromEntries(STAGE_ORDER.map((s) => [s, { status: "waiting" }]));

export const usePipelineStore = create<PipelineStore>((set) => ({
  jobId: null,
  queuePosition: null,
  stages: initStages(),
  formula: null,
  validateResult: null,
  datasetPreview: null,
  error: null,
  isComplete: false,
  setJobId: (id) => set({ jobId: id }),
  setQueuePosition: (pos) => set({ queuePosition: pos }),
  updateStage: (stage, s) => set((st) => ({ stages: { ...st.stages, [stage]: s } })),
  setFormula: (f) => set({ formula: f }),
  setValidateResult: (r) => set({ validateResult: r }),
  setDatasetPreview: (d) => set({ datasetPreview: d }),
  setError: (e) => set({ error: e }),
  setComplete: () => set({ isComplete: true }),
  loadSnapshot: (snapshot) => {
    const doneStages: Record<string, StageState> = Object.fromEntries(
      STAGE_ORDER.map((s) => [s, { status: "done" }])
    );
    set({
      jobId: snapshot.jobId ?? "historical-run",
      queuePosition: null,
      stages: doneStages,
      formula: snapshot.formula,
      validateResult: snapshot.validateResult,
      datasetPreview: snapshot.datasetPreview,
      error: null,
      isComplete: true,
    });
  },
  reset: () => set({ jobId: null, queuePosition: null, stages: initStages(),
    formula: null, validateResult: null, datasetPreview: null, error: null, isComplete: false }),
}));
