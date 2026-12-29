// Apply the saved scheme before the first stylesheet is painted.
(() => {
  const url = new URL(location.href);
  const override = url.searchParams.get('lang');
  let locale;
  if (override === 'en' || override === 'zh') {
    locale = override;
    // Consume the request once. A later in-app switch must survive reload.
    url.searchParams.delete('lang');
    history.replaceState(history.state, '', url);
  }
  try {
    if (locale) localStorage.setItem('lens.locale', locale);
    else locale = localStorage.getItem('lens.locale');
  } catch {
    // Fall back to the browser language when storage is disabled.
  }
  document.documentElement.lang =
    locale === 'en' || (locale !== 'zh' && /^en(?:-|$)/i.test(navigator.language)) ? 'en' : 'zh-CN';
  try {
    const theme = localStorage.getItem('lens.theme');
    const dark =
      theme === 'dark' || (theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    if (dark) document.querySelector('meta[name="theme-color"]').content = '#151618';
  } catch {
    document.documentElement.dataset.theme = 'light';
  }
})();
