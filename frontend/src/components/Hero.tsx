import { useNavigate } from "react-router-dom";

const TECH_BADGES = ["SymPy", "BGE Retrieval", "GPT-OSS", "NumPy", "FAISS"];

const EXAMPLES = [
  { emoji: "🏏", title: "Cricket ball drag", sub: "Predict horizontal range", scenario: "A cricket ball of mass 0.156 kg launched at sea level with air resistance", known: "initial speed 22-33 m/s, launch angle 30-60 deg, air density 1.2 kg/m3, Cd 0.47", predict: "horizontal distance the ball travels" },
  { emoji: "🚗", title: "Car braking distance", sub: "Predict stopping distance", scenario: "A car braking on a wet road with rolling resistance", known: "mass 1500 kg, initial velocity 10-30 m/s, friction coefficient 0.3-0.7, reaction time 0.8-1.2 s", predict: "total stopping distance" },
  { emoji: "🔬", title: "Pendulum with damping", sub: "Predict oscillation period", scenario: "A simple pendulum with air damping swinging in a fluid medium", known: "length 0.3-2.0 m, mass 0.05-0.5 kg, damping coefficient 0.01-0.1", predict: "oscillation period" },
];

export default function Hero() {
  const navigate = useNavigate();

  return (
    <section className="relative overflow-hidden min-h-[88vh] flex items-center justify-center">
      {/* Floating orbs */}
      <div className="absolute inset-0 pointer-events-none">
        <div className="animate-float1 absolute top-1/4 left-1/4 w-72 h-72 rounded-full opacity-20"
          style={{ background: "radial-gradient(circle, #a855f7, transparent 70%)", filter: "blur(40px)" }} />
        <div className="animate-float2 absolute bottom-1/3 right-1/4 w-96 h-96 rounded-full opacity-15"
          style={{ background: "radial-gradient(circle, #22d3ee, transparent 70%)", filter: "blur(50px)" }} />
        <div className="animate-float3 absolute top-1/2 right-1/3 w-48 h-48 rounded-full opacity-10"
          style={{ background: "radial-gradient(circle, #ec4899, transparent 70%)", filter: "blur(35px)" }} />
      </div>

      <div className="relative z-10 max-w-4xl mx-auto px-6 text-center space-y-8">
        {/* Badge */}
        <div className="inline-block px-4 py-1.5 rounded-full text-xs font-mono border border-cyan/30 text-cyan"
          style={{ background: "rgba(34,211,238,0.08)" }}>
          Physics × AI × Machine Learning
        </div>

        {/* Heading */}
        <h1 className="text-5xl md:text-7xl font-heading font-bold tracking-tight leading-[1.1]">
          Generate{" "}
          <span className="gradient-text">Physics-Grounded</span>
          <br />Datasets for ML
        </h1>

        {/* Subtitle */}
        <p className="text-muted text-lg md:text-xl leading-relaxed max-w-2xl mx-auto">
          Describe a physics scenario in plain English. phys.csv retrieves real formulas,
          composes realistic corrections, and outputs a statistically verified ML-ready CSV.
        </p>

        {/* Tech badges */}
        <div className="flex flex-wrap justify-center gap-2">
          {TECH_BADGES.map((b) => (
            <span key={b} className="px-3 py-1 rounded-full text-xs font-mono text-cyan border border-cyan/20"
              style={{ background: "rgba(34,211,238,0.06)" }}>{b}</span>
          ))}
        </div>

        {/* CTA */}
        <div className="flex flex-col sm:flex-row gap-4 justify-center items-center">
          <button onClick={() => navigate("/generate")} className="btn-primary text-base px-8 py-3">
            Generate Dataset →
          </button>
          <p className="text-muted text-sm">No signup · Free · ~60 seconds</p>
        </div>

        {/* Example cards */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-8">
          {EXAMPLES.map((ex) => (
            <button key={ex.title} onClick={() => navigate("/generate", { state: ex })}
              className="glass-card p-4 text-left hover:border-purple/30 transition-all duration-200 hover:shadow-glow-purple group">
              <div className="text-2xl mb-2">{ex.emoji}</div>
              <div className="text-sm font-medium text-primary group-hover:text-cyan transition-colors">{ex.title}</div>
              <div className="text-xs text-muted mt-0.5">{ex.sub}</div>
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
