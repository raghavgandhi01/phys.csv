import { useMemo } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import type { DatasetPreview } from "../store/pipelineStore";

interface Props {
  preview: DatasetPreview;
  targetColumn: string;
}

export default function TargetHistogram({ preview, targetColumn }: Props) {
  const data = useMemo(() => {
    const colIdx = preview.columns.indexOf(targetColumn);
    if (colIdx < 0) return [];
    const values = preview.rows.map((r) => Number(r[colIdx])).filter((v) => isFinite(v));
    if (!values.length) return [];
    const min = Math.min(...values);
    const max = Math.max(...values);
    // Sturges' rule clamped to [5, 20]
    const BINS = Math.min(20, Math.max(5, Math.ceil(Math.log2(values.length + 1) + 1)));
    const step = (max - min) / BINS || 1;
    const bins = Array.from({ length: BINS }, (_, i) => ({
      label: `${(min + i * step).toFixed(2)}`,
      count: 0,
    }));
    values.forEach((v) => {
      const idx = Math.min(Math.floor((v - min) / step), BINS - 1);
      bins[idx].count++;
    });
    return bins;
  }, [preview, targetColumn]);

  if (!data.length) return null;

  return (
    <div className="soft-card p-6 space-y-4">
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div className="flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-canvas-apricot border border-ink/20" />
          <h3 className="text-xs font-mono uppercase tracking-wider text-ink font-semibold">
            Target Distribution: <span className="text-ink font-bold">{targetColumn}</span>
          </h3>
        </div>
        <span className="text-xs font-mono text-ink-muted">
          Continuous Empirical Density
        </span>
      </div>

      <ResponsiveContainer width="100%" height={190}>
        <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id="warmBarGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#F6CD8D" stopOpacity={0.95} />
              <stop offset="100%" stopColor="#FEEBBE" stopOpacity={0.4} />
            </linearGradient>
          </defs>
          <XAxis
            dataKey="label"
            tick={{ fill: "#68625B", fontSize: 10, fontFamily: "JetBrains Mono" }}
            interval={Math.ceil(data.length / 5)}
            axisLine={{ stroke: "#E6DEC8" }}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: "#68625B", fontSize: 10, fontFamily: "JetBrains Mono" }}
            axisLine={{ stroke: "#E6DEC8" }}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              background: "#FFFDF9",
              border: "1px solid #E6DEC8",
              borderRadius: 8,
              color: "#2C2825",
              fontFamily: "JetBrains Mono",
              fontSize: 12,
              boxShadow: "0 4px 12px rgba(44, 40, 37, 0.08)",
            }}
            formatter={(v: number) => [`${v} samples`, "Frequency"]}
            labelFormatter={(lbl) => `Value: ${lbl}`}
          />
          <Bar
            dataKey="count"
            fill="url(#warmBarGrad)"
            stroke="#2C2825"
            strokeWidth={1}
            radius={[4, 4, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
