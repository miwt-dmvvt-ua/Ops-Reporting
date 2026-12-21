/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html"],
  theme: {
    extend: {
      maxWidth: {
        "1600px": "1600px",
      },
      fontSize: {
        "2xs": ["0.65rem", { lineHeight: "1rem" }],
      },
    },
  },
  safelist: [
    {
      pattern:
        /^(bg|text|border)-(rose|amber|sky|emerald|violet|red|slate|cyan|green|blue|orange)-(50|100|200|300|400|500|600|700|800|900)$/,
      variants: ["hover"],
    },
    {
      pattern:
        /^(bg|text|border)-(rose|amber|sky|emerald|violet|slate)-(50|100)$/,
      variants: ["hover"],
    },
    "bg-white",
    "bg-white/10",
    "bg-white/90",
    "shadow",
    "shadow-sm",
    "font-bold",
    "ring-2",
    "ring-[#0284c7]",
    "ring-[#c59b27]",
    "ring-[#0f766e]",
  ],
  plugins: [],
};
