import type { ValidateResult } from "../store/pipelineStore";

interface Props {
  result: ValidateResult;
}

function MetricBox({
  value,
  label,
  sublabel,
  passed,
}: {
  value: string;
  label: string;
  sublabel?: string;
  passed?: boolean;
}) {
  return (
    <div className="soft-card p-4 text-center space-y-1">
      <div
        className={`text-2xl font-bold font-mono tabular-nums ${
          passed === true
            ? "text-status-verified"
            : passed === false
            ? "text-status-error"
            : "text-ink"
        }`}
      >
        {value}
      </div>
      <div className="text-xs font-heading font-semibold text-ink uppercase tracking-wider">
        {label}
      </div>
      {sublabel && (
        <div className="text-[11px] font-mono text-ink-muted">{sublabel}</div>
      )}
    </div>
  );
}

export default function MetricCards({ result }: Props) {
  const fmt3 = (v: number | undefined | null) => (v ?? 0).toFixed(3);
  const fmt1 = (v: number | undefined | null) => (v ?? 0).toFixed(1);
  const issues = result.issues ?? [];

  const rfPass = (result.rf_r2 ?? 0) >= 0.85;
  const lrPass = (result.lr_r2 ?? 0) >= 0.7;

  const tier = result.verification_tier || (result.passed ? "LEVEL_3_PHYSICALLY_VERIFIED" : "LEVEL_0_FAILED");
  const tierName = result.tier_name || (result.passed ? "Physically Verified & ML-Ready" : "Validation Failed");
  const tierDesc = result.tier_desc || (result.passed
    ? "CAS constraints satisfied · Physical regime respected · SymPy gradient invariants verified · ML learnable (R² ≥ 0.85)"
    : "Physical consistency check or regression convergence threshold not met");

  const isLevel3 = tier === "LEVEL_3_PHYSICALLY_VERIFIED";
  const isLevel2 = tier === "LEVEL_2_PHYSICALLY_ADMISSIBLE";
  const isLevel1 = tier === "LEVEL_1_SYMBOLICALLY_CONSISTENT";

  const bannerBg = isLevel3
    ? "bg-ink text-[#FFFDF9] border border-ink/40"
    : isLevel2
    ? "bg-[#3B2D1D] text-[#FFFDF9] border border-[#B45309]/50"
    : isLevel1
    ? "bg-[#1E293B] text-[#FFFDF9] border border-[#3B82F6]/40"
    : "bg-[#7F1D1D] text-[#FFFDF9] border border-[#7F1D1D]";

  const badgeIcon = isLevel3 ? (
    <span className="text-canvas-apricot font-black text-xl">[✓]</span>
  ) : isLevel2 ? (
    <span className="text-amber-400 font-black text-xl">[~]</span>
  ) : isLevel1 ? (
    <span className="text-sky-400 font-black text-xl">[i]</span>
  ) : (
    <span className="text-red-300 font-black text-xl">[✕]</span>
  );

  return (
    <div className="space-y-4">
      {/* Payoff Banner */}
      <div className={`rounded-2xl p-5 text-center transition-all shadow-md ${bannerBg}`}>
        <div className="text-base md:text-lg font-bold font-heading tracking-wide uppercase flex items-center justify-center gap-2">
          {badgeIcon}
          <span className="text-[#FFFDF9]">{tierName}</span>
        </div>
        <p className="text-xs font-mono mt-1 text-[#D6D3D1]">
          {tierDesc}
        </p>

        {/* Verification Hierarchy Progress */}
        <div className="mt-3 pt-3 border-t border-white/10 flex items-center justify-center gap-4 text-xs font-mono">
          <span className={`flex items-center gap-1 ${result.level1_passed ?? (isLevel1 || isLevel2 || isLevel3) ? "text-emerald-400 font-bold" : "text-white/40"}`}>
            {(result.level1_passed ?? (isLevel1 || isLevel2 || isLevel3)) ? "✓" : "○"} L1: Symbolic
          </span>
          <span className="text-white/20">→</span>
          <span className={`flex items-center gap-1 ${result.level2_passed ?? (isLevel2 || isLevel3) ? "text-emerald-400 font-bold" : "text-white/40"}`}>
            {(result.level2_passed ?? (isLevel2 || isLevel3)) ? "✓" : "○"} L2: Admissible
          </span>
          <span className="text-white/20">→</span>
          <span className={`flex items-center gap-1 ${result.level3_passed ?? isLevel3 ? "text-emerald-400 font-bold" : "text-white/40"}`}>
            {(result.level3_passed ?? isLevel3) ? "✓" : "○"} L3: Verified
          </span>
        </div>
      </div>

      {/* 4-Metric Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <MetricBox
          value={fmt3(result.rf_r2)}
          label="Random Forest R²"
          sublabel={rfPass ? "≥ 0.85 (Pass)" : "< 0.85 (Fail)"}
          passed={rfPass}
        />
        <MetricBox
          value={fmt3(result.lr_r2)}
          label="Linear Reg. R²"
          sublabel={lrPass ? "Baseline linear" : "Non-linear"}
        />
        <MetricBox
          value={`${fmt1(result.cv)}%`}
          label="Target Spread CV"
          sublabel="Coeff. of Variation"
        />
        <div className="soft-card p-4 text-center space-y-1">
          <div className="text-xl font-bold font-mono text-ink truncate px-1">
            {result.top_feature ?? "—"}
          </div>
          <div className="text-xs font-heading font-semibold text-ink uppercase tracking-wider">
            Top Predictor
          </div>
          <div className="text-[11px] font-mono text-ink-muted">
            r = {(result.top_corr ?? 0) >= 0 ? "+" : ""}
            {fmt3(result.top_corr)}
          </div>
        </div>
      </div>

      {/* Issues list */}
      {issues.length > 0 && (
        <div className="rounded-xl p-4 border border-red-200 bg-red-50 space-y-1.5 text-xs font-mono">
          <div className="font-bold text-status-error uppercase tracking-wider">
            Detected Physical Issues:
          </div>
          {issues.map((iss, i) => (
            <div key={i} className="text-red-900 flex items-start gap-2">
              <span className="text-status-error font-bold">•</span>
              <span>{iss}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
