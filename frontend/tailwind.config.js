/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#F97316",
          hover: "#EA580C",
          light: "#FFEDD5",
          subtle: "#FFF7ED",
        },
        surface: {
          bg: "#FFF7ED",
          card: "#FFFFFF",
          muted: "#FAFAF9",
        },
        ink: {
          DEFAULT: "#1C1917",
          secondary: "#78716C",
          muted: "#A8A29E",
        },
        line: {
          DEFAULT: "#E7E5E4",
          strong: "#D6D3D1",
        },
        status: {
          success: "#16A34A",
          warning: "#D97706",
          error: "#DC2626",
          info: "#2563EB",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        heading: ["Manrope", "Inter", "system-ui", "sans-serif"],
      },
      boxShadow: {
        card: "0 1px 2px 0 rgba(28, 25, 23, 0.04), 0 1px 3px 0 rgba(28, 25, 23, 0.03)",
        elevated: "0 10px 25px -5px rgba(28, 25, 23, 0.08), 0 4px 10px -4px rgba(28, 25, 23, 0.04)",
      },
      borderRadius: {
        card: "0.75rem",
        control: "0.5rem",
      },
    },
  },
  plugins: [],
};
