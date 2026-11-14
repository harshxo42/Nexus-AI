/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        nexus: {
          50: '#f0f7ff',
          100: '#e0effe',
          200: '#bae0fd',
          500: '#0066ff',
          600: '#0052cc',
          700: '#003d99',
          900: '#0a192f',
          darkBg: '#0b0f19',
          darkCard: '#111827',
          darkBorder: '#1f2937'
        }
      }
    },
  },
  plugins: [],
}
