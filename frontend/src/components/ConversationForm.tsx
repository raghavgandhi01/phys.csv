import { useState, useEffect } from "react";
import { useLocation } from "react-router-dom";
import type { EnhancedData } from "./EnhancerBox";

export interface FormData {
  scenario: string;
  known: string;
  predict: string;
  samples: number;
  noise_level: number;
}

interface Props {
  onSubmit: (data: FormData) => void;
  isLoading: boolean;
  initialData?: EnhancedData | null;
}

export default function ConversationForm({ onSubmit, isLoading, initialData }: Props) {
  const location = useLocation();
  const prefill = (location.state as Partial<FormData> & { scenario?: string }) || {};

  const [scenario, setScenario] = useState(prefill.scenario || "");
  const [known, setKnown] = useState(prefill.known || "");
  const [predict, setPredict] = useState(prefill.predict || "");
  const [samples, setSamples] = useState<number | string>(1000);
  const [noiseLevel, setNoiseLevel] = useState(0);
  const [scenarioError, setScenarioError] = useState("");

  // Sync location.state prefill on mount
  useEffect(() => {
    if (prefill.scenario) setScenario(prefill.scenario);
    if (prefill.known) setKnown(prefill.known);
    if (prefill.predict) setPredict(prefill.predict);
  }, []);

  // Populate all 3 fields when AI enhancer fires "Use this in my form"
  useEffect(() => {
    if (!initialData) return;
    if (initialData.scenario) setScenario(initialData.scenario);
    if (initialData.known)    setKnown(initialData.known);
    if (initialData.predict)  setPredict(initialData.predict);
  }, [initialData]);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!scenario.trim()) {
      setScenarioError("Physical scenario description is required.");
      return;
    }
    setScenarioError("");
    const parsedSamples = typeof samples === "number" ? samples : parseInt(samples, 10);
    const validSamples = isNaN(parsedSamples) ? 1000 : Math.max(100, Math.min(30000, parsedSamples));
    setSamples(validSamples);

    onSubmit({
      scenario: scenario.trim(),
      known: known.trim(),
      predict: predict.trim(),
      samples: validSamples,
      noise_level: parseFloat((noiseLevel / 100).toFixed(4)), // convert % → 0.0–0.05
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      <div className="border-b border-border pb-3">
        <h2 className="text-lg font-bold font-heading text-ink">
          Experiment Specification
        </h2>
        <p className="text-xs text-ink-muted mt-0.5">
          Define physical phenomena, initial conditions, and target quantities.
        </p>
      </div>

      {/* [1/5] Scenario */}
      <div className="space-y-1.5">
        <label className="block text-xs font-bold font-mono text-ink uppercase tracking-wide">
          <span className="text-ink-muted mr-1.5">[1/5]</span>Physical Scenario Description
        </label>
        <textarea
          rows={4}
          value={scenario}
          onChange={(e) => {
            setScenario(e.target.value);
            if (scenarioError) setScenarioError("");
          }}
          className={`input-field font-sans ${
            scenarioError ? "border-status-error focus:border-status-error" : ""
          }`}
          placeholder="Describe the physical bodies, interactions, and boundary conditions..."
        />
        {scenarioError && (
          <p className="text-status-error text-xs font-mono">{scenarioError}</p>
        )}
      </div>

      {/* [2/5] Known Variables */}
      <div className="space-y-1.5">
        <label className="block text-xs font-bold font-mono text-ink uppercase tracking-wide">
          <span className="text-ink-muted mr-1.5">[2/5]</span>Known Variables &amp; Ranges
        </label>
        <textarea
          rows={3}
          value={known}
          onChange={(e) => setKnown(e.target.value)}
          className="input-field font-mono text-xs"
          placeholder="Specify known physical variables and numeric ranges..."
        />
      </div>

      {/* [3/5] Predict / Target */}
      <div className="space-y-1.5">
        <label className="block text-xs font-bold font-mono text-ink uppercase tracking-wide">
          <span className="text-ink-muted mr-1.5">[3/5]</span>Target Quantity
        </label>
        <input
          type="text"
          value={predict}
          onChange={(e) => setPredict(e.target.value)}
          className="input-field font-sans"
          placeholder="Target physical quantity or symbol to predict..."
        />
      </div>

      {/* [4/5] Sample Size */}
      <div className="space-y-1.5">
        <label className="block text-xs font-bold font-mono text-ink uppercase tracking-wide">
          <span className="text-ink-muted mr-1.5">[4/5]</span>Dataset Row Count
        </label>
        <div className="flex items-center gap-3">
          <input
            type="number"
            value={samples}
            min={100}
            max={30000}
            step={100}
            onChange={(e) => setSamples(e.target.value)}
            onBlur={() => {
              const val = typeof samples === "number" ? samples : parseInt(samples, 10);
              if (isNaN(val) || val < 100) setSamples(100);
              else if (val > 30000) setSamples(30000);
              else setSamples(val);
            }}
            className="input-field w-36 font-mono text-sm"
          />
          <span className="text-xs text-ink-muted font-mono">
            rows
          </span>
        </div>
      </div>

      {/* [5/5] Errors-in-Variables (EIV) Noise */}
      <div className="space-y-2 p-4 rounded-xl bg-card-subtle border border-border">
        <div className="flex items-center justify-between">
          <label className="text-xs font-bold font-mono text-ink uppercase tracking-wide">
            <span className="text-ink-muted mr-1.5">[5/5]</span>Instrument EIV Noise
          </label>
          <span className="font-mono text-xs font-bold px-2.5 py-1 rounded bg-white border border-border text-ink shadow-xs">
            {noiseLevel === 0
              ? "0.0% · Exact Ground Truth"
              : noiseLevel <= 2.0
              ? `±${noiseLevel.toFixed(1)}% · Lab Precision Sensor`
              : `±${noiseLevel.toFixed(1)}% · Real-World Field Noise`}
          </span>
        </div>

        <input
          type="range"
          min={0}
          max={5}
          step={0.1}
          value={noiseLevel}
          onChange={(e) => setNoiseLevel(parseFloat(e.target.value))}
          className="w-full h-2 rounded-lg appearance-none cursor-pointer bg-border accent-ink"
        />

        <div className="flex justify-between text-[10px] font-mono text-ink-muted/60 px-0.5">
          <span>0%</span>
          <span>5%</span>
        </div>

        {noiseLevel > 0 && (
          <p className="text-[11px] font-mono text-ink-muted border-t border-border/50 pt-2 mt-1">
            Generates dual columns: <span className="font-bold text-ink">_true</span> (noise-free CAS invariant) and <span className="font-bold text-ink">_measured</span> (Gaussian EIV perturbations).
          </p>
        )}
      </div>

      {/* Action Button */}
      <button
        id="generate-dataset-btn"
        type="submit"
        disabled={isLoading || !scenario.trim()}
        className="btn-primary w-full py-3 text-sm font-semibold flex items-center justify-center gap-2 shadow-soft disabled:opacity-50 scroll-mt-32"
      >
        {isLoading ? (
          <>
            <span className="animate-spin w-4 h-4 border-2 border-ink border-t-transparent rounded-full inline-block" />
            <span>Assembling Causal DAG...</span>
          </>
        ) : (
          <span>Derive Laws &amp; Generate Dataset →</span>
        )}
      </button>
    </form>
  );
}
