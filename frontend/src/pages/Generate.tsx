import { useState } from "react";
import { useNavigate } from "react-router-dom";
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
import { usePipelineStore } from "../store/pipelineStore";

type View = "form" | "pipeline" | "results";

export default function Generate() {
  const navigate = useNavigate();
  const store = usePipelineStore();
  const [view, setView] = useState<View>("form");
  const [isLoading, setIsLoading] = useState(false);
  const [prefillData, setPrefillData] = useState<EnhancedData | null>(null);

  async function handleSubmit(data: FormData) {
    store.reset();
    setIsLoading(true);
    try {
      const res = await axios.post("/api/generate", data);
      store.setJobId(res.data.job_id);
      if (res.data.position > 0) store.setQueuePosition(res.data.position);
      setView("pipeline");
    } catch (err) {
      console.error(err);
      alert("Failed to start pipeline. Is the backend running?");
    } finally {
      setIsLoading(false);
    }
  }

  const vr = store.validateResult;
  const preview = store.datasetPreview;
  const targetCol = preview?.columns?.at(-1) ?? "";

  return (
    <div className="min-h-screen bg-base text-primary">
      <Header />
      <main className="max-w-3xl mx-auto px-4 pt-10 pb-20 space-y-6">

        {view === "form" && (
          <>
            <div>
              <h1 className="text-3xl font-heading font-bold gradient-text mb-1">Generate Dataset</h1>
              <p className="text-muted text-sm">Describe your scenario — phys.csv handles the physics.</p>
            </div>
            <EnhancerBox onEnhancedData={setPrefillData} />
            <ConversationForm
              onSubmit={handleSubmit}
              isLoading={isLoading}
              initialData={prefillData}
            />
          </>
        )}


        {view === "pipeline" && (
          <PipelineProgress
            onComplete={() => setView("results")}
            onReset={() => { store.reset(); setView("form"); }}
          />
        )}

        {/* RF5: fallback if pipeline completes but validate event was missed */}
        {view === "results" && !vr && (
          <div className="glass-card p-8 text-center space-y-4">
            <p className="text-warning font-medium">Results unavailable</p>
            <p className="text-muted text-sm">The validation stage did not return data. This may be a transient error.</p>
            <button onClick={() => { store.reset(); setView("form"); }}
              className="btn-ghost text-sm">← Back to Form</button>
          </div>
        )}

        {view === "results" && vr && (
          <>
            <div className="flex items-center justify-between">
              <h1 className="text-2xl font-heading font-bold gradient-text">Results</h1>
              <button onClick={() => { store.reset(); setView("form"); }}
                className="btn-ghost text-sm">← New Dataset</button>
            </div>

            <MetricCards result={vr} />

            {store.formula && <FormulaCard formula={store.formula} />}

            {preview && preview.rows.length > 0 && (
              <TargetHistogram preview={preview} targetColumn={targetCol} />
            )}

            {preview && preview.rows.length > 0 && (
              <DatasetTable
                preview={preview}
                totalRows={vr.num_rows ?? undefined}
              />
            )}

            {store.jobId && <DownloadSection jobId={store.jobId} />}
          </>
        )}
      </main>
    </div>
  );
}
