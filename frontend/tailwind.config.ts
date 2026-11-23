import type { Config } from "tailwindcss";

// Palette and type are explained in docs/architecture.md (design notes).
// Status colours are always paired with a border style, a label and an icon: never colour alone.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: "#0b3b5b", soft: "#3d5a73" },
        paper: "#f3f6f9",
        sheet: "#ffffff",
        rule: "#c5d2dd",
        highlighter: "#ffe14d",
        matched: { DEFAULT: "#0f766e", wash: "#e8f5f3" },
        uncertain: { DEFAULT: "#9a5b00", wash: "#fdf3e1" },
        missing: { DEFAULT: "#475569", wash: "#eef1f5" },
        alert: { DEFAULT: "#b42318", wash: "#fdecea" },
      },
      fontFamily: {
        // "Document" type is for anything that is, or quotes, the resume. UI type is for controls.
        document: ['"Newsreader Variable"', "Georgia", "Times New Roman", "serif"],
        ui: ['"Public Sans Variable"', "system-ui", "Segoe UI", "Roboto", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
