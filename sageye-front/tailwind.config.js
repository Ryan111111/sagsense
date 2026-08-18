/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        app: {
          bg: 'var(--app-background)',
          surface: 'var(--app-surface)',
          'surface-elevated': 'var(--app-surface-elevated)',
          'surface-muted': 'var(--app-surface-muted)',
          'surface-subtle': 'var(--app-surface-subtle)',
          foreground: 'var(--app-foreground)',
          muted: 'var(--app-muted-foreground)',
          label: 'var(--app-label-foreground)',
          border: 'var(--app-border)',
          'border-subtle': 'var(--app-border-subtle)',
          primary: 'var(--app-primary)',
          'primary-hover': 'var(--app-primary-hover)',
          accent: 'var(--app-accent)',
          'accent-muted': 'var(--app-accent-muted)',
          'accent-foreground': 'var(--app-accent-foreground)',
          'nav-active-bg': 'var(--app-nav-active-bg)',
          'nav-active-text': 'var(--app-nav-active-text)',
          input: 'var(--app-input-bg)',
          header: 'var(--app-header-bg)',
          sidebar: 'var(--app-sidebar-bg)',
          clock: 'var(--app-clock-bg)',
          'clock-text': 'var(--app-clock-text)',
        },
      },
      boxShadow: {
        app: '0 4px 24px var(--app-shadow)',
      },
    },
  },
  plugins: [],
}
