/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eef9ff",
          100: "#d9f1ff",
          200: "#bce7ff",
          300: "#8ed7ff",
          400: "#59beff",
          500: "#339dff",
          600: "#1a7af5",
          700: "#1363e1",
          800: "#1651b6",
          900: "#18468f",
          950: "#132c57",
        },
        surface: {
          900: "#0b0f17",
          800: "#111827",
          700: "#1a2234",
          600: "#243049",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["Outfit", "Inter", "sans-serif"],
      },
      boxShadow: {
        glow: "0 0 40px rgba(51, 157, 255, 0.15)",
        card: "0 4px 24px rgba(0, 0, 0, 0.25)",
      },
    },
  },
  plugins: [],
};
