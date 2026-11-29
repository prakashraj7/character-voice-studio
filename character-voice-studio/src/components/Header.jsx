export default function Header() {
  const toggleTheme = () => {
    const r = document.documentElement;
    const dark = r.dataset.theme
      ? r.dataset.theme === 'dark'
      : matchMedia('(prefers-color-scheme: dark)').matches;
    r.dataset.theme = dark ? 'light' : 'dark';
  };

  return (
    <header>
      <div className="logo">
        <img src="/logo.svg" width="36" height="30" alt="" aria-hidden="true" />
        <div>
          <b>Character Voice Studio</b>
          <small>Track 3 of Gyan Builds AI Matrix</small>
        </div>
      </div>
      <button aria-label="Switch light or dark theme" onClick={toggleTheme}>
        🌗
      </button>
    </header>
  );
}
