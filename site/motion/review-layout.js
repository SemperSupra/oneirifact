/* R260: non-destructive UI-only movement list visibility. */
(() => {
  const toggle = document.getElementById('toggle-clip-panel');
  const studio = document.getElementById('studio');
  if (!toggle || !studio) return;
  function setCollapsed(collapsed) {
    studio.dataset.clipsCollapsed = String(collapsed);
    toggle.setAttribute('aria-expanded', String(!collapsed));
    toggle.textContent = collapsed ? 'Show movement list' : 'Hide movement list';
  }
  setCollapsed(false);
  toggle.addEventListener('click', () => setCollapsed(studio.dataset.clipsCollapsed !== 'true'));
})();
