import { useState, useRef, useEffect } from "react";
import axios from "axios";
import Header from "../components/Header";
import EnhancerBox, { EnhancedData } from "../components/EnhancerBox";
import ConversationForm, { FormData } from "../components/ConversationForm";
import PipelineProgress from "../components/PipelineProgress";
import MetricCards from "../components/MetricCards";
import FormulaCard from "../components/FormulaCard";
import TargetHistogram from "../components/TargetHistogram";
import DatasetTable from "../components/DatasetTable";
import DownloadSection from "../components/DownloadSection";
import Sidebar from "../components/Sidebar";
import { usePipelineStore, STAGE_ORDER } from "../store/pipelineStore";
import { useHistoryStore, HistoryRecord } from "../store/historyStore";

type WorkbenchView = "idle" | "running" | "results";

const STAGE_DISPLAY_NAMES: Record<string, string> = {
  conversation: "Extract",
  physics: "Physics",
  retrieve: "Retrieve",
  lock: "Lock",
  formula: "Derive",
  generate: "Generate",
  validate: "Validate",
};

export default function Workbench() {
  const store = usePipelineStore();
  const [view, setView] = useState<WorkbenchView>("idle");
  const [isLoading, setIsLoading] = useState(false);
  const [prefillData, setPrefillData] = useState<EnhancedData | null>(null);

  const formSectionRef = useRef<HTMLDivElement>(null);
  const runningSectionRef = useRef<HTMLDivElement>(null);
  const resultsSectionRef = useRef<HTMLDivElement>(null);

  const { addRecord } = useHistoryStore();
  const lastScenarioRef = useRef<string>("");
  const savedJobIdRef = useRef<string | null>(null);

  // Smoothly move the viewport down as pipeline starts or results unfold
  useEffect(() => {
    if (view === "running") {
      runningSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (view === "results") {
      resultsSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [view]);

  function handleEnhancedData(data: EnhancedData) {
    setPrefillData(data);
    lastScenarioRef.current = data.expanded_scenario;
    setTimeout(() => {
      const btn = document.getElementById("generate-dataset-btn");
      if (btn) {
        btn.scrollIntoView({ behavior: "smooth", block: "center" });
      } else {
        formSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }, 150);
  }

  async function handleSubmit(data: FormData) {
    lastScenarioRef.current = data.scenario;
    store.reset();
    setIsLoading(true);
    setView("running");
    try {
      const res = await axios.post("/api/generate", data);
      store.setJobId(res.data.job_id);
      if (res.data.position > 0) store.setQueuePosition(res.data.position);
    } catch (err) {
      console.error("Failed to start pipeline:", err);
      alert("Failed to start simulation. Check that the backend server is running.");
      setView("idle");
    } finally {
      setIsLoading(false);
    }
  }

  function handleReset() {
    store.reset();
    setView("idle");
  }

  const vr = store.validateResult;
  const preview = store.datasetPreview;
  const targetCol = preview?.columns?.at(-1) ?? "";

  // Auto-save completed simulation to persistent history
  useEffect(() => {
    if (
      view === "results" &&
      vr &&
      store.formula &&
      store.jobId &&
      savedJobIdRef.current !== store.jobId
    ) {
      savedJobIdRef.current = store.jobId;
      addRecord({
        id: store.jobId,
        scenario: lastScenarioRef.current || prefillData?.expanded_scenario || "Custom Physical Simulation",
        target: store.formula.target || "Target",
        samples: vr.num_rows ?? 1000,
        noise_level: 0.02,
        rf_r2: vr.rf_r2,
        passed: vr.passed,
        formula: store.formula,
        validateResult: vr,
        datasetPreview: preview,
      });
    }
  }, [view, vr, store.formula, store.jobId, preview, prefillData, addRecord]);

  function handleLoadHistory(_record: HistoryRecord) {
    setView("results");
    setTimeout(() => {
      resultsSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 100);
  }

  function handleNewSimulation() {
    store.reset();
    setView("idle");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  return (
    <div className="h-screen text-ink flex bg-canvas-buttermilk selection:bg-canvas-apricot selection:text-ink overflow-hidden">
      {/* Swiss-Linear / ChatGPT Left Sidebar */}
      <Sidebar onSelectRecord={handleLoadHistory} onNewSimulation={handleNewSimulation} />

      {/* Main Content Pane (Smoothly resizes with sidebar and scrolls independently) */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-y-auto transition-all duration-300 ease-in-out">
        <Header />

      {/* Top Pipeline Stage Stepper */}
      <div className="border-b border-border bg-[#FFFDF9]/85 backdrop-blur-md sticky top-16 z-20 py-2.5 px-2 sm:px-4 md:px-8 shadow-xs">
        <div className="max-w-6xl mx-auto grid grid-cols-7 gap-1 sm:gap-2">
          {STAGE_ORDER.map((stage, idx) => {
            const status = store.stages[stage]?.status ?? "waiting";
            const isRunning = status === "running";
            const isDone = status === "done";
            const label = STAGE_DISPLAY_NAMES[stage] ?? stage;
            return (
              <div
                key={stage}
                className={`min-w-0 flex items-center justify-center gap-1 sm:gap-1.5 py-1 px-1 sm:px-2 rounded-full transition-all duration-300 ${
                  isRunning
                    ? "bg-canvas-apricot text-ink font-bold shadow-pill border border-ink/20 scale-[1.02]"
                    : isDone
                    ? "bg-emerald-50 text-emerald-900 border border-emerald-200"
                    : "text-ink-muted/50 border border-transparent"
                }`}
              >
                <span
                  className={`w-5 h-5 md:w-4 md:h-4 rounded-full flex items-center justify-center text-[10px] font-bold flex-shrink-0 ${
                    isDone
                      ? "bg-status-verified text-white"
                      : isRunning
                      ? "bg-ink text-canvas-apricot animate-pulse"
                      : "bg-border text-ink-muted"
                  }`}
                >
                  {isDone ? "✓" : idx + 1}
                </span>
                <span className="hidden xl:inline whitespace-nowrap text-[11px] font-mono font-medium">
                  {label}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Main Shape-Shifting 2-Column Workbench Canvas */}
      <main className="max-w-7xl mx-auto w-full px-4 md:px-8 py-8 flex-1">
        {/* Page Title & Purpose - Positioned above the grid for clean 1:1 symmetry */}
        <div className="mb-6 space-y-1">
          <h1 className="text-2xl md:text-3xl font-extrabold tracking-tight text-ink font-heading">
            NLP Symbolic Synthesis
          </h1>
          <p className="text-xs md:text-sm text-ink-muted">
            Turn natural language into physics-accurate datasets for ML projects and experiments.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          
          {/* Left Column: Inputs & Scientific Controls */}
          <div
            className={`transition-all duration-500 ease-in-out ${
              view === "results"
                ? "lg:col-span-5 space-y-6"
                : "lg:col-span-6 space-y-6"
            }`}
          >
            <EnhancerBox onEnhancedData={handleEnhancedData} />

            <div ref={formSectionRef} className="soft-card p-6 md:p-7 scroll-mt-28">
              <ConversationForm
                onSubmit={handleSubmit}
                isLoading={isLoading}
                initialData={prefillData}
              />
            </div>
          </div>

          {/* Right Column: Reactive Shape-Shifting Output Plane */}
          <div
            className={`transition-all duration-500 ease-in-out ${
              view === "results"
                ? "lg:col-span-7 space-y-6"
                : "lg:col-span-6 space-y-6"
            }`}
          >
            {/* STATE 1: IDLE / READY */}
            {view === "idle" && (
              <div className="soft-card p-8 md:p-12 text-center space-y-4 flex flex-col items-center justify-center min-h-[480px]">
                <div className="w-12 h-12 rounded-2xl bg-canvas-apricot/30 border border-border flex items-center justify-center text-ink shadow-soft">
                  <svg className="w-6 h-6 text-ink" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                </div>
                <div className="max-w-md space-y-1.5">
                  <h3 className="text-lg font-bold text-ink font-heading">
                    Ready to Generate
                  </h3>
                  <p className="text-xs md:text-sm text-ink-muted leading-relaxed">
                    Describe your physical system and click generate. The engine derives the governing equations, runs validation checks, and compiles clean numerical data for your ML models.
                  </p>
                </div>
              </div>
            )}

            {/* STATE 2: RUNNING / TELEMETRY STREAM */}
            {view === "running" && (
              <div
                ref={runningSectionRef}
                className="soft-card p-6 md:p-8 space-y-6 animate-pop-in scroll-mt-28"
              >
                <PipelineProgress
                  onComplete={() => setView("results")}
                  onReset={handleReset}
                />
              </div>
            )}

            {/* STATE 3: RESULTS UNFOLDED (THE PAYOFF) */}
            {view === "results" && (
              <div
                ref={resultsSectionRef}
                className="space-y-6 animate-pop-in scroll-mt-28"
              >
                {/* Status Bar */}
                <div className="flex items-center justify-between bg-[#FFFDF9] border border-border p-4 rounded-2xl shadow-soft">
                  <div className="flex items-center gap-3">
                    <span className="w-2.5 h-2.5 rounded-full bg-canvas-apricot border border-ink/20" />
                    <div>
                      <span className="font-bold text-sm text-ink font-heading">
                        Simulation Completed
                      </span>
                      <p className="text-xs font-mono text-ink-muted">
                        Matrix compiled with {(vr?.num_rows ?? 1000).toLocaleString()} numerical rows
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={handleReset}
                    className="px-3 py-1.5 rounded-full text-xs font-mono font-medium border border-border bg-card-subtle hover:bg-canvas-cream text-ink transition-colors"
                  >
                    ← Reset Workbench
                  </button>
                </div>

                {/* Metric Summary Cards */}
                {vr && <MetricCards result={vr} />}

                {/* Formula Derivation Card */}
                {store.formula && <FormulaCard formula={store.formula} />}

                {/* Distribution Histogram */}
                {preview && preview.rows.length > 0 && (
                  <TargetHistogram preview={preview} targetColumn={targetCol} />
                )}

                {/* Dense Monospace Pandas Table */}
                {preview && preview.rows.length > 0 && (
                  <DatasetTable
                    preview={preview}
                    totalRows={vr?.num_rows ?? undefined}
                  />
                )}

                {/* Download Section */}
                {store.jobId && <DownloadSection jobId={store.jobId} />}
              </div>
            )}
          </div>
        </div>
      </main>
      </div>
    </div>
  );
}
