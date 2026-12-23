(function() {
  var t;
  try { t = localStorage.getItem('pr-theme'); } catch { /* Use system theme. */ }
  document.documentElement.dataset.theme =
    (t === 'dark' || t === 'light')
      ? t
      : (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
})();
