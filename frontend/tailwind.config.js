/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Geist Sans"', "Geist", "Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ['"Geist Mono"', "JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        surface: "var(--bg-main)",
        sidebar: "var(--bg-sidebar)",
        card: "var(--bg-card)",
        subtle: "var(--bg-subtle)",
        ink: "var(--text-primary)",
        muted: "var(--text-secondary)",
        line: "var(--border-subtle)",
        accent: {
          DEFAULT: "var(--accent-primary)",
          hover: "var(--accent-hover)",
          contrast: "var(--accent-contrast)",
          soft: "var(--accent-soft)",
        },
        secondary: {
          DEFAULT: "var(--accent-secondary)",
          soft: "var(--secondary-soft)",
        },
        tertiary: {
          DEFAULT: "var(--accent-tertiary)",
          soft: "var(--tertiary-soft)",
        },
      },
    },
  },
  plugins: [],
};
