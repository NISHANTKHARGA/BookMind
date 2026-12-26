/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        cream: "#FAF6EF",
        parchment: "#F3EBDD",
        ink: "#1B2A4A",
        inksoft: "#46557A",
        clay: "#C96F4A",
        claydark: "#A85838",
        sage: "#7D8C6F",
        gold: "#D9A441",
      },
      fontFamily: {
        display: ["Fraunces", "Georgia", "serif"],
        sans: ["Inter", "system-ui", "sans-serif"],
      },
      boxShadow: {
        card: "0 10px 30px -12px rgba(27,42,74,0.18)",
        lift: "0 18px 40px -16px rgba(27,42,74,0.28)",
      },
    },
  },
  plugins: [],
};
