import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "var(--font-plus-jakarta)",
          "Plus Jakarta Sans",
          "Noto Sans Devanagari",
          "Noto Sans Gurmukhi",
          "system-ui",
          "sans-serif",
        ],
      },
      colors: {
        brass: {
          DEFAULT: "#C68B2E",
          light: "#D9A14A",
          soft: "#FBF4E7",
        },
        hotel: {
          navy: "#121A26",
          slate: "#1C2738",
          canvas: "#F6F7FA",
          border: "#E2E6ED",
        },
      },
    },
  },
  plugins: [],
};

export default config;
