/** @type {import("tailwindcss").Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: {
          apricot: "#F6CD8D",
          buttermilk: "#FEEBBE",
          cream: "#FFF8E7",
          ivory: "#FFFDF9",
        },
        card: {
          DEFAULT: "#FFFDF9",
          subtle: "#FAF5E8",
          hover: "#FFF9ED",
        },
        ink: {
          DEFAULT: "#2C2825",
          muted: "#68625B",
          faint: "#9C948A",
        },
        border: {
          DEFAULT: "rgba(234, 212, 170, 0.5)",
          focus: "#E5BC70",
        },
        status: {
          verified: "#15803D",
          "verified-bg": "#DCFCE7",
          amber: "#D97706",
          "amber-bg": "#FEF3C7",
          error: "#991B1B",
          "error-bg": "#FEE2E2",
        },
        // Legacy fallbacks for components transitioning
        base: "#FEEBBE",
        surface: "#FFFDF9",
        primary: "#2C2825",
        muted: "#68625B",
      },
      fontFamily: {
        sans: ["Inter", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "Roboto", "sans-serif"],
        heading: ["Inter", "-apple-system", "BlinkMacSystemFont", "sans-serif"],
        mono: ["JetBrains Mono", "Fira Code", "ui-monospace", "monospace"],
      },
      boxShadow: {
        soft: "0 4px 20px -2px rgba(214, 180, 120, 0.15), 0 2px 6px -1px rgba(214, 180, 120, 0.08)",
        pill: "0 2px 8px -1px rgba(214, 180, 120, 0.25)",
        card: "0 1px 3px rgba(0,0,0,0.04), 0 6px 24px rgba(214, 180, 120, 0.12)",
      },
    },
  },
  plugins: [],
};
