'use strict';
// One shared navigation and appearance preference for the human model demos.
(() => {
  const script = document.currentScript;
  const base = new URL('../', script.src);
  const routes = [
    ['home', '', 'Home'],
    ['anatomy', 'anatomy/', 'Anatomy'],
    ['morph', 'morph/', 'Body shape'],
    ['motion', 'motion/', 'Motion']
  ];
  const relative = location.pathname.slice(base.pathname.length);
  const current = routes.find(([key, path]) => path && relative.startsWith(path))?.[0] || 'home';
  document.documentElement.dataset.humanRoute = current;
  let header = document.getElementById('human-header');
  if (!header) {
    header = document.createElement('header');
    header.id = 'human-header';
    document.body.prepend(header);
  }
  header.className = 'human-header';
  const originalTheme = document.getElementById('theme');
  let themeLabel = originalTheme?.closest('label');
  const theme = originalTheme || document.createElement('select');
  if (!originalTheme) {
    theme.id = 'human-theme';
    for (const [value, name] of [['system', 'System'], ['light', 'Light'], ['dark', 'Dark']]) theme.add(new Option(name, value));
    themeLabel = document.createElement('label');
    themeLabel.htmlFor = theme.id;
    themeLabel.append('Theme ', theme);
  }
  themeLabel.className = 'human-theme';
  const brand = document.createElement('a');
  brand.className = 'human-brand';
  brand.href = base.href;
  brand.textContent = 'Oneirifact';
  const nav = document.createElement('nav');
  nav.className = 'human-nav';
  nav.setAttribute('aria-label', 'Human model demos');
  for (const [key, path, label] of routes) {
    const a = document.createElement('a');
    a.href = new URL(path, base).href;
    a.textContent = label;
    a.dataset.humanPage = key;
    if (current === key) a.setAttribute('aria-current', 'page');
    nav.append(a);
  }
  header.replaceChildren(brand, nav, themeLabel);
  const main = document.querySelector('main');
  if (main) {
    main.id ||= 'human-main';
    if (!document.querySelector('a.human-skip, a.skip')) {
      const skip = document.createElement('a');
      skip.className = 'human-skip';
      skip.href = '#' + main.id;
      skip.textContent = 'Skip to model controls';
      document.body.prepend(skip);
    }
  }
  function apply(value) {
    if (!['system', 'light', 'dark'].includes(value)) value = 'system';
    theme.value = value;
    document.documentElement.dataset.theme = value;
    try { localStorage.setItem('oneirifact-theme', value); } catch {}
  }
  let saved = 'system';
  try { saved = localStorage.getItem('oneirifact-theme') || saved; } catch {}
  apply(saved);
  theme.addEventListener('change', () => apply(theme.value));
  window.addEventListener('storage', event => {
    if (event.key === 'oneirifact-theme') apply(event.newValue || 'system');
  });
  document.documentElement.dataset.humanShell = 'ready';
})();
