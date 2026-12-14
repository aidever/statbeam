try {
  if (localStorage.getItem('statbeam-theme') === 'dark') document.documentElement.dataset.theme = 'dark'
} catch { /* Private browsing may disable local storage. */ }
