import { useState, useEffect, useRef } from "react";

export interface EnhancedData {
  scenario: string;
  known: string;
  predict: string;
}

interface Props {
  onEnhancedData: (data: EnhancedData) => void;
}

export default function EnhancerBox({ onEnhancedData }: Props) {
  const [idea, setIdea] = useState("");
  const [displayed, setDisplayed] = useState("");
  const [fullText, setFullText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [isDone, setIsDone] = useState(false);
  const [enhancedData, setEnhancedData] = useState<EnhancedData>({
    scenario: "",
    known: "",
    predict: "",
  });
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const outputRef = useRef<HTMLDivElement>(null);
  const applyBtnRef = useRef<HTMLButtonElement>(null);

  // Auto-scroll to apply button when expansion completes
  useEffect(() => {
    if (isDone) {
      setTimeout(() => {
        applyBtnRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }, 100);
    }
  }, [isDone]);

  // Organic LED Light-Up Effect: Actual letters appear out-of-order over ~2 seconds with subtle flicker
  useEffect(() => {
    if (!fullText) {
      setDisplayed("");
      setIsDone(false);
      return;
    }

    setIsDone(false);
    const target = fullText;
    const chars = target.split("");
    const nonSpaceIndices: number[] = [];

    // Collect all indices that have letters/characters (preserving spaces and newlines)
    chars.forEach((ch, idx) => {
      if (ch !== " " && ch !== "\n" && ch !== "\t") {
        nonSpaceIndices.push(idx);
      }
    });

    // Randomize the order in which letters light up
    const shuffleOrder = [...nonSpaceIndices].sort(() => Math.random() - 0.5);

    // Rapid-fire high-speed LED ignition: 22ms frame rate, finishes in 200ms - 500ms
    // • Short text: ~200ms
    // • Medium text: ~300ms - 400ms
    // • Long text: ~500ms max
    const tickInterval = 22;
    const totalTicks = Math.min(22, Math.max(9, Math.round(nonSpaceIndices.length / 18)));
    let tick = 0;
    const activeIndices = new Set<number>();
    let blinkIndex: number | null = null;

    if (timerRef.current) clearInterval(timerRef.current);

    timerRef.current = setInterval(() => {
      tick++;
      const progress = Math.min(1, tick / totalTicks);
      const targetCount = Math.floor(progress * shuffleOrder.length);

      // Add newly lit letters to active set
      while (activeIndices.size < targetCount && activeIndices.size < shuffleOrder.length) {
        activeIndices.add(shuffleOrder[activeIndices.size]);
      }

      // LED bulb flicker: 40% chance one active letter blinks off for this single frame
      if (tick < totalTicks && Math.random() < 0.4 && activeIndices.size > 3) {
        const activeArray = Array.from(activeIndices);
        blinkIndex = activeArray[Math.floor(Math.random() * activeArray.length)];
      } else {
        blinkIndex = null;
      }

      const currentDisplay = chars
        .map((ch, idx) => {
          if (ch === " " || ch === "\n" || ch === "\t") return ch;
          // Flickering LED bulb momentarily off
          if (idx === blinkIndex) return " ";
          // Letter lit up and visible
          if (activeIndices.has(idx) || tick >= totalTicks) return ch;
          // Not yet lit
          return " ";
        })
        .join("");

      setDisplayed(currentDisplay);

      if (tick >= totalTicks) {
        if (timerRef.current) clearInterval(timerRef.current);
        setDisplayed(target);
        setIsDone(true);
      }
    }, tickInterval);

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [fullText]);

  async function expand() {
    if (!idea.trim() || loading) return;
    setLoading(true);
    setError("");
    setFullText("");
    setDisplayed("");
    setIsDone(false);
    setEnhancedData({ scenario: "", known: "", predict: "" });

    // Smoothly scroll down so user immediately sees the parsing state
    setTimeout(() => {
      outputRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 60);

    try {
      const res = await fetch("/api/enhance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ idea }),
      });
      const raw = await res.text();
      let json: {
        text?: string;
        scenario?: string;
        known?: string;
        predict?: string;
        error?: string;
      };
      try {
        json = JSON.parse(raw);
      } catch {
        setError("Server returned non-JSON response: " + raw.slice(0, 100));
        return;
      }
      if (json.error) {
        setError(json.error);
        return;
      }
      if (!json.text) {
        setError("No response received from enhancement service.");
        return;
      }
      setEnhancedData({
        scenario: json.scenario || json.text || "",
        known: json.known || "",
        predict: json.predict || "",
      });
      setFullText(json.text);
    } catch (e) {
      setError("Failed to connect to backend: " + String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="soft-card p-5 space-y-4">
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-canvas-apricot border border-ink/20" />
          <h3 className="text-xs font-bold font-mono uppercase tracking-wider text-ink">
            Scenario Assistant
          </h3>
        </div>
        <span className="text-[11px] font-mono text-ink-muted">
          LLM Prompt Expansion
        </span>
      </div>

      <p className="text-xs text-ink-muted">
        Type an informal problem description. The engine parses governing principles and variables automatically.
      </p>

      <div className="flex gap-2">
        <input
          type="text"
          value={idea}
          onChange={(e) => setIdea(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && expand()}
          className="input-field flex-1 py-2 text-xs"
          placeholder="Enter a physical concept or informal problem statement to expand..."
        />
        <button
          onClick={expand}
          disabled={loading || !idea.trim()}
          className="btn-primary px-4 py-2 text-xs font-semibold whitespace-nowrap disabled:opacity-50"
        >
          {loading ? "Parsing..." : "Expand →"}
        </button>
      </div>

      {error && (
        <p className="text-xs text-status-error font-mono px-1">{error}</p>
      )}

      {(displayed || loading || fullText) && (
        <div
          ref={outputRef}
          className="rounded-xl border border-border bg-card-subtle overflow-hidden space-y-3 shadow-inner scroll-mt-24"
        >
          {/* LED Letter Reveal Output */}
          <div className="p-4 text-xs font-mono text-ink leading-relaxed">
            <div className="text-[10px] text-ink-muted uppercase tracking-wider font-bold mb-2">
              Identified Principles &amp; Formulation
            </div>

            {loading && !displayed ? (
              <p className="text-ink-muted animate-pulse font-mono">
                Extracting physical constraints &amp; conservation laws...
              </p>
            ) : (
              <p className="whitespace-pre-wrap select-text font-mono leading-relaxed">
                {displayed}
              </p>
            )}
          </div>

          {/* Structured fields review & auto-fill button (Unfolds upon completion) */}
          {isDone && (
            <div className="border-t border-border p-4 bg-white/70 space-y-3 animate-pop-in">
              <div className="text-[10px] font-mono font-bold uppercase tracking-wider text-ink-muted">
                Structured Field Mapping
              </div>

              <div className="space-y-1 text-xs font-mono">
                <span className="text-ink-muted">[1] Scenario:</span>
                <p className="p-2 rounded bg-card-subtle border border-border text-ink text-[11px]">
                  {enhancedData.scenario}
                </p>
              </div>

              {enhancedData.known && (
                <div className="space-y-1 text-xs font-mono">
                  <span className="text-ink-muted">[2] Known Variables:</span>
                  <p className="p-2 rounded bg-card-subtle border border-border text-ink text-[11px]">
                    {enhancedData.known}
                  </p>
                </div>
              )}

              {enhancedData.predict && (
                <div className="space-y-1 text-xs font-mono">
                  <span className="text-ink-muted">[3] Target Variable:</span>
                  <p className="p-2 rounded bg-card-subtle border border-border text-ink text-[11px]">
                    {enhancedData.predict}
                  </p>
                </div>
              )}

              <button
                ref={applyBtnRef}
                onClick={() => onEnhancedData({ ...enhancedData })}
                className="btn-primary w-full py-2.5 text-xs font-semibold mt-2 shadow-soft"
              >
                Use This Scenario &amp; Proceed to Generate ↓
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
