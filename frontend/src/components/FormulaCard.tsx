import { useMemo, useState } from "react";
import katex from "katex";
import type { FormulaModel } from "../store/pipelineStore";

interface Props {
  formula: FormulaModel;
}

export default function FormulaCard({ formula }: Props) {
  const [copiedType, setCopiedType] = useState<"latex" | "python" | null>(null);

  const fullLatex = useMemo(() => {
    const rhs = formula.latex || formula.expression || "";
    return `${formula.target} = ${rhs}`;
  }, [formula.latex, formula.expression, formula.target]);

  const renderedLatex = useMemo(() => {
    try {
      return katex.renderToString(fullLatex, {
        throwOnError: false,
        displayMode: true,
      });
    } catch {
      return null;
    }
  }, [fullLatex]);

  function copyToClipboard(text: string, type: "latex" | "python") {
    navigator.clipboard.writeText(text);
    setCopiedType(type);
    setTimeout(() => setCopiedType(null), 1800);
  }

  const directionLabel = (dir?: string) =>
    dir === "less_than_one"
      ? { text: "↓ Dampens target magnitude", cls: "text-amber-800 bg-amber-50 border-amber-200" }
      : dir === "greater_than_one"
      ? { text: "↑ Amplifies target magnitude", cls: "text-indigo-800 bg-indigo-50 border-indigo-200" }
      : { text: "~ Parametric modification", cls: "text-ink-muted bg-card-subtle border-border" };

  return (
    <div className="soft-card overflow-hidden">
      {/* Header Bar */}
      <div className="px-6 py-4 border-b border-border flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <span className="w-2.5 h-2.5 rounded-full bg-canvas-apricot border border-ink/20" />
          <h3 className="text-xs font-mono uppercase tracking-wider text-ink font-semibold">
            Closed-Form Symbolic Invariant
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => copyToClipboard(fullLatex, "latex")}
            className="px-2.5 py-1 text-xs font-mono rounded border border-border bg-card-subtle hover:bg-canvas-cream text-ink transition-colors"
          >
            {copiedType === "latex" ? "✓ Copied LaTeX" : "Copy LaTeX"}
          </button>
          <button
            onClick={() => copyToClipboard(`${formula.target} = ${formula.expression}`, "python")}
            className="px-2.5 py-1 text-xs font-mono rounded border border-border bg-card-subtle hover:bg-canvas-cream text-ink transition-colors"
          >
            {copiedType === "python" ? "✓ Copied Python" : "Copy Python"}
          </button>
        </div>
      </div>

      <div className="p-6 space-y-5">
        {/* KaTeX Display Canvas */}
        <div className="rounded-xl p-6 text-center overflow-x-auto bg-card-subtle border border-border/80 shadow-inner">
          {renderedLatex ? (
            <div
              dangerouslySetInnerHTML={{ __html: renderedLatex }}
              className="katex-display text-ink font-heading text-lg md:text-xl selection:bg-canvas-apricot"
            />
          ) : (
            <code className="font-mono text-sm text-ink break-all font-semibold">
              {formula.target} = {formula.expression}
            </code>
          )}
        </div>

        {/* Feature Grounding Chips */}
        <div>
          <span className="text-xs font-mono text-ink-muted block mb-2">
            INDEPENDENT GROUNDED FEATURES:
          </span>
          <div className="flex flex-wrap gap-2">
            {formula.features.map((f) => (
              <span
                key={f}
                className="px-2.5 py-1 rounded-md text-xs font-mono bg-canvas-cream text-ink border border-border font-medium"
              >
                {f}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Physical Corrections Applied */}
      {formula.corrections && formula.corrections.length > 0 && (
        <div className="border-t border-border bg-card-subtle/50 px-6 py-4 space-y-3">
          <p className="text-xs font-mono uppercase tracking-wider text-ink-muted font-medium">
            Parametric Corrections &amp; Non-Idealities ({formula.corrections.length})
          </p>
          <div className="space-y-2">
            {formula.corrections.map((c, i) => {
              const dir = directionLabel(c.direction);
              return (
                <div
                  key={i}
                  className="flex items-start justify-between gap-3 text-xs rounded-lg p-3 bg-white border border-border"
                >
                  <div className="space-y-0.5">
                    <span className="font-mono font-bold text-ink">
                      {c.name ?? `Correction [${i + 1}]`}
                    </span>
                    {c.removes_approximation && (
                      <p className="text-ink-muted text-[11px]">
                        Removes textbook approximation: <em>{c.removes_approximation}</em>
                      </p>
                    )}
                  </div>
                  <span className={`px-2 py-0.5 rounded text-[10px] font-mono border ${dir.cls}`}>
                    {dir.text}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
