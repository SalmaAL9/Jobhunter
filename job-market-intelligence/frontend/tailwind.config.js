/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#15263d",
        muted: "#6d7d90",
        canvas: "#f5f7fb",
        teal: "#087f78",
      },
      boxShadow: {
        card: "0 10px 35px rgba(34, 57, 82, 0.055)",
      },
    },
  },
  plugins: [],
};
