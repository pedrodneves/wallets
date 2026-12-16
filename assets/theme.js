/* Loaded in each page's <head>, before anything is drawn: applies the
   visitor's saved light/dark choice, so the page never flashes the wrong
   theme. Dark is the default, as on the Canton Foundation site. It lives in
   a file, not inline, because the pages' Content-Security-Policy only lets
   scripts load from this site. */
try {
  if (localStorage.getItem("wallets-theme") === "light") {
    document.documentElement.dataset.theme = "light";
    document.querySelector('meta[name="theme-color"]').content = "#F5F4EF";
  }
} catch (e) { /* storage blocked: stay dark */ }
