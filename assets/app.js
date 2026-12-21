/* ==========================================================================
   wallets.canton.foundation — app.js
   One script for all three pages. Each HTML page sets
   <body data-page="directory|matrix|wallet"> and this file draws the
   matching page from data.json (built by scripts/build_data.py).
   No frameworks, no build step: works as-is on GitHub Pages.
   ========================================================================== */

(function () {
  "use strict";

  // ---- Constants ---------------------------------------------------------

  // Public repo the whole site is generated from.
  const REPO = "https://github.com/canton-foundation/wallets";
  const CONTRIBUTING = REPO + "/blob/main/CONTRIBUTING.md";
  const LIST_URL = CONTRIBUTING + "#applying-as-a-new-wallet-provider";
  const VERIFY_URL = CONTRIBUTING + "#third-party-verification";
  // CF logos: the grey mark from the CF logo pack, as on the CF Development
  // Fund dashboard. Dark theme: the pack's Light logo, with white lines
  // between the diamonds of the C. Light theme and print: its Dark logo,
  // with lines in Canton Black. ?v= is the HTML's version number, so a new
  // logo is never stale.
  const LOGO = { dark: "assets/Canton-Foundation-Logo-Light.svg?v=19", light: "assets/Canton-Foundation-Logo-Dark.svg?v=19" };
  // Both CF logos for one spot; styles.css shows the one that fits. Neither
  // is lazy: a theme switch or a printout then never waits for its logo.
  const cfLogos = (cls, w, h) => ["dark", "light"].map((t) =>
    `<img class="cf-logo on-${t}${cls ? " " + cls : ""}" src="${LOGO[t]}" alt="Canton Foundation" width="${w}" height="${h}">`).join("");
  // Browser UI colour (<meta name="theme-color">) for each theme.
  const THEME_COLOR = { dark: "#030206", light: "#F5F4EF" };

  // The four features shown on every directory card, with short labels.
  const KEY_FEATURES = [
    ["cc_support", "Canton Coin"],
    ["cip_0056_transfer", "CIP-0056 transfers"],
    ["cip_0103_dapp_api", "CIP-0103 dApp API"],
    ["walletconnect_support", "WalletConnect"],
  ];

  // Inline SVG icons (stroke uses currentColor so CSS sets the colour).
  const ICON = {
    check: '<svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true"><path d="M2.5 7.5l3 3 6-7" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    shield: '<svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true"><path d="M7 1.5l4.5 1.8v3.4c0 2.8-2 4.8-4.5 5.8-2.5-1-4.5-3-4.5-5.8V3.3z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>',
    cross: '<svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true"><path d="M3.5 3.5l7 7M10.5 3.5l-7 7" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    // The theme switch's icons, as in the Development Fund dashboard
    sun: '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4.2" fill="currentColor"/><path d="M12 2.5v2.6M12 18.9v2.6M2.5 12h2.6M18.9 12h2.6M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    moon: '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z" fill="currentColor"/></svg>',
    search: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="7" cy="7" r="5" stroke="currentColor" stroke-width="1.5"/><path d="M11 11l3 3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
  };

  // ---- Small helpers -----------------------------------------------------

  // Escape text before putting it into HTML (data comes from YAML files
  // anyone can open a PR against, so never trust it as markup).
  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  // Only allow http(s) links into href attributes.
  function safeUrl(url) {
    return /^https?:\/\//i.test(url || "") ? esc(url) : "#";
  }

  // Two-letter monogram tile text: "Ledger Wallet" -> "LW", "Dfns" -> "Df".
  function initials(name) {
    const words = String(name).split(/\s+/).filter(Boolean);
    if (words.length > 1) return (words[0][0] + words[1][0]).toUpperCase();
    return (name.slice(0, 1).toUpperCase() + name.slice(1, 2).toLowerCase());
  }

  // A logo URL from data.json, only if it points into assets/logos/.
  function logoUrl(src) {
    return /^assets\/logos\/[\w.-]+(\?v=\w+)?$/.test(src || "") ? esc(src) : "";
  }

  // The square tile beside a wallet's name: its logo if it has one (from
  // assets/logos/logos.json, copied into data.json by build_data.py),
  // otherwise its initials. "fill" logos are complete app icons that cover
  // the whole tile; "on_light" is a second file for the light theme, for
  // marks too pale to see there. Hidden from screen readers because the
  // name is always printed right next to it.
  function tile(w) {
    const logo = w.logo || {};
    const src = logoUrl(logo.src), onLight = logoUrl(logo.on_light);
    if (!src) return `<span class="mono-tile" aria-hidden="true">${esc(initials(w.name))}</span>`;
    let imgs = `<img src="${src}" alt=""${onLight ? ' class="on-dark"' : ""}>`;
    if (onLight) imgs += `<img src="${onLight}" alt="" class="on-light">`;
    return `<span class="mono-tile${logo.fill ? " mono-tile--fill" : ""}" aria-hidden="true">${imgs}</span>`;
  }

  // "2026-12-10 13:13 UTC" -> "10 Dec 2026" (anything else is shown as-is).
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function niceDate(value) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value || "");
    return m && MONTHS[+m[2] - 1] ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[1]}` : String(value || "");
  }

  // "2026-12-10 13:13 UTC" -> "10 Dec 2026, 13:13 UTC" (the footer's timestamp).
  function niceDateTime(value) {
    const m = /^\d{4}-\d{2}-\d{2}[ T](\d{2}:\d{2})\s*(.*)$/.exec(value || "");
    return m ? `${niceDate(value)}, ${m[1]}${m[2] ? " " + m[2] : ""}` : niceDate(value);
  }

  // "https://www.dfns.co/path" -> "dfns.co"
  function domain(url) {
    try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return url || ""; }
  }

  // Values of a freetext feature for a wallet, as an array of strings.
  function textOf(wallet, id) {
    const claim = wallet.features[id];
    return claim && claim.values ? claim.values : [];
  }

  // "Browser-extension" -> "Browser extension" for display.
  function pretty(value) {
    return String(value).replace(/-/g, " ").replace(/^./, (c) => c.toUpperCase());
  }

  // Does this claim count as "the wallet says yes"?
  function isYes(claim) {
    return claim && (claim.status === "proof" || claim.status === "attested");
  }

  // Read / write query-string state so filtered views can be shared as links.
  function getParams() { return new URLSearchParams(location.search); }
  function setParams(obj) {
    const p = new URLSearchParams();
    Object.keys(obj).forEach((k) => {
      const v = obj[k];
      if (v === "" || v == null || v === false || (Array.isArray(v) && !v.length)) return;
      p.set(k, Array.isArray(v) ? v.join(",") : v === true ? "1" : v);
    });
    const qs = p.toString();
    history.replaceState(null, "", location.pathname + (qs ? "?" + qs : "") + location.hash);
  }

  // ---- Shared chrome: header and footer ---------------------------------

  // The floating capsule nav, laid out as in the Canton Foundation's
  // Development Fund dashboard. On a bar of 1100px or less the links fold
  // into the burger menu; below 320px the yellow "List your wallet" button
  // moves into that menu too (the "menu-only" items). styles.css has the
  // other narrow-bar steps. The current page's link is marked; a wallet page
  // sits under the directory, so there Directory is the current section.
  function renderHeader(page) {
    const current = (key) => page === key ? ' aria-current="page"'
      : page === "wallet" && key === "directory" ? ' aria-current="true"' : "";
    const link = (href, label, key) =>
      `<li><a class="trig" href="${href}"${current(key)}>${label}</a></li>`;
    // One half of the Dark | Light switch, pressed when its theme is on
    const themeButton = (value, label, icon) =>
      `<button type="button" value="${value}" aria-pressed="${currentTheme() === value}" aria-label="${label} theme">${icon}<span>${label}</span></button>`;
    document.getElementById("site-header").innerHTML = `
      <nav class="nav" aria-label="Main">
        <a class="brand" href="index.html" aria-label="Canton Foundation Wallet Directory, home">
          ${cfLogos("brand-logo", 94, 26)}
          <span class="brand-divider" aria-hidden="true"></span>
          <span class="brand-title">Wallet Directory</span>
        </a>
        <ul class="nav__menu" id="nav-menu">
          ${link("index.html", "Directory", "directory")}
          ${link("matrix.html", "Feature matrix", "matrix")}
          ${link(howHref(page), "How listing works", "how")}
          <li class="menu-only menu-only--net"><a class="trig" href="${REPO}" target="_blank" rel="noopener">GitHub <span class="ext" aria-hidden="true"></span></a></li>
          <li class="menu-only menu-only--cta"><a class="trig" href="${LIST_URL}" target="_blank" rel="noopener">List your wallet <span class="arr" aria-hidden="true">→</span></a></li>
        </ul>
        <div class="nav__right">
          <a class="nav__net" href="${REPO}" target="_blank" rel="noopener">GitHub <span aria-hidden="true">↗</span></a>
          <div class="theme-switch" role="group" aria-label="Colour theme">
            ${themeButton("dark", "Dark", ICON.moon)}
            ${themeButton("light", "Light", ICON.sun)}
          </div>
          <a class="nav-cta" href="${LIST_URL}" target="_blank" rel="noopener">List your wallet</a>
          <button type="button" class="burger" aria-label="Open menu" aria-expanded="false" aria-controls="nav-menu"><span></span><span></span></button>
        </div>
      </nav>`;
  }

  // "How listing works" is a section of the directory: on the directory
  // itself the link just scrolls there, so the visitor's filters stay.
  function howHref(page) {
    return page === "directory" ? "#how" : "index.html#how";
  }

  // Burger menu, the capsule turning solid once the page scrolls, and the
  // thin progress line along the top of the window.
  function setupNav() {
    const wrap = document.getElementById("site-header");
    const nav = wrap.querySelector(".nav");
    const burger = nav.querySelector(".burger");
    const setOpen = (on) => {
      nav.classList.toggle("is-open", on);
      burger.setAttribute("aria-expanded", String(on));
      burger.setAttribute("aria-label", on ? "Close menu" : "Open menu");
    };
    burger.addEventListener("click", (e) => { e.stopPropagation(); setOpen(!nav.classList.contains("is-open")); });
    nav.querySelector(".nav__menu").addEventListener("click", (e) => { if (e.target.closest("a")) setOpen(false); });
    document.addEventListener("click", (e) => { if (!nav.contains(e.target)) setOpen(false); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && nav.classList.contains("is-open")) { setOpen(false); burger.focus(); }
    });

    const bar = document.querySelector(".progress");
    let ticking = false;
    const onScroll = () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(() => {
        const y = window.scrollY, max = document.documentElement.scrollHeight - window.innerHeight;
        wrap.classList.toggle("is-solid", y > 24);
        if (bar) bar.style.transform = `scaleX(${max > 0 ? Math.min(1, y / max) : 0})`;
        ticking = false;
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    onScroll();
  }

  // ---- Light / dark theme ----------------------------------------------
  // The current theme lives on <html data-theme="…">. assets/theme.js, loaded
  // in each page's <head>, sets it before anything is drawn (no flash of the
  // wrong theme); these functions handle the nav's Dark | Light switch afterwards.
  // Dark is the default, as on the Canton Foundation site.

  const THEME_KEY = "wallets-theme";   // localStorage key for the choice

  // "light" or "dark", whichever is active right now.
  function currentTheme() {
    return document.documentElement.dataset.theme === "light" ? "light" : "dark";
  }

  // Press the switch's button for the theme that is on, and match the
  // browser's UI colour to it (styles.css swaps the CF logo).
  function paintTheme() {
    const theme = currentTheme();
    document.querySelectorAll(".theme-switch button").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.value === theme));
    });
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = THEME_COLOR[theme];
  }

  // Show a theme, remember it, repaint.
  function setTheme(theme) {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem(THEME_KEY, theme); } catch (e) { /* private mode: still works for this visit */ }
    paintTheme();
  }

  function setupThemeToggle() {
    paintTheme();
    document.querySelectorAll(".theme-switch button").forEach((b) => {
      b.addEventListener("click", () => { if (b.value !== currentTheme()) setTheme(b.value); });
    });
  }

  // Soft spotlight on wallet cards that follows the pointer (CSS reads
  // --mx / --my). Skipped when the visitor prefers reduced motion.
  function setupSpotlight() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    document.addEventListener("pointermove", (e) => {
      const c = e.target.closest && e.target.closest(".card");
      if (!c) return;
      const r = c.getBoundingClientRect();
      c.style.setProperty("--mx", (e.clientX - r.left) + "px");
      c.style.setProperty("--my", (e.clientY - r.top) + "px");
    }, { passive: true });
  }

  // Blocks below the hero rise in once as they scroll into view, a few at a
  // time (the CF site's .rv). Called after a page is drawn, as everything is
  // drawn from data.json. A block is shown as soon as its top edge is 40px
  // into the window, so even a very tall one never sits there invisible.
  // Visitors who prefer reduced motion just see everything.
  function setupReveals(root) {
    const els = [...root.querySelectorAll(".rv")];
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) {
      els.forEach((el) => el.classList.add("is-in"));
      return;
    }
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (!e.isIntersecting) return;
        const el = e.target;
        const sibs = [...el.parentElement.children].filter((c) => c.classList.contains("rv"));
        el.style.transitionDelay = Math.min(sibs.indexOf(el), 5) * 70 + "ms";
        el.classList.add("is-in");
        io.unobserve(el);
      });
    }, { threshold: 0, rootMargin: "0px 0px -40px 0px" });
    els.forEach((el) => io.observe(el));
  }

  // Footer in the CF site's layout: brand column, three link columns, and a
  // bottom line saying which commit of canton-foundation/wallets this is.
  function renderFooter(data) {
    // The ↗ marker is glued to its label (no space), as on the CF site, so
    // it never wraps onto a line of its own in a narrow column.
    const ext = (href, label) => `<li><a href="${href}" target="_blank" rel="noopener">${label}</a></li>`;
    const commit = data && data.source_commit
      ? ` at <a href="${REPO}/commit/${esc(data.source_commit)}" target="_blank" rel="noopener"><code>${esc(data.source_commit)}</code></a>` : "";
    const when = data && data.generated_at ? ` · updated ${esc(niceDateTime(data.generated_at))}` : "";
    document.getElementById("site-footer").innerHTML = `
      <div class="wrap">
        <div class="foot__grid">
          <div class="foot__brand">
            ${cfLogos("", 101, 28)}
            <p>Canton Network wallet providers, the features they support, and the public evidence behind each claim.</p>
            <div class="socials">
              <a href="https://www.linkedin.com/company/106042105/" target="_blank" rel="noopener">LinkedIn</a>
              <a href="https://x.com/CantonFdn" target="_blank" rel="noopener">X</a>
              <a href="https://github.com/canton-foundation" target="_blank" rel="noopener">GitHub</a>
            </div>
          </div>
          <div><h4>Wallet Directory</h4><ul>
            <li><a href="index.html">Directory</a></li>
            <li><a href="matrix.html">Feature matrix</a></li>
            <li><a href="${howHref(document.body.dataset.page)}">How listing works</a></li>
          </ul></div>
          <div><h4>Contribute</h4><ul>
            ${ext(LIST_URL, 'List your wallet<span class="ext" aria-hidden="true"></span>')}
            ${ext(VERIFY_URL, 'Verify a claim<span class="ext" aria-hidden="true"></span>')}
            ${ext(CONTRIBUTING, 'Contributing guide<span class="ext" aria-hidden="true"></span>')}
            ${ext(REPO, 'Source<span class="ext" aria-hidden="true"></span>')}
          </ul></div>
          <div><h4>Canton</h4><ul>
            ${ext("https://canton.foundation", "Canton Foundation")}
            ${ext("https://www.canton.network/", 'Canton Network<span class="ext" aria-hidden="true"></span>')}
            ${ext("https://directory.canton.foundation/", "Partner directory")}
            ${ext("https://dev-hub.canton.foundation/", "Developer Hub")}
          </ul></div>
        </div>
        <div class="foot__bottom">
          <span>© ${new Date().getFullYear()} Canton Foundation</span>
          <span>Generated from <a href="${REPO}" target="_blank" rel="noopener">canton-foundation/wallets</a>${commit}${when}</span>
        </div>
      </div>`;
  }

  // ---- Breadcrumb back to the directory (matrix + wallet pages) -----------
  // The first crumb is a plain link to index.html. If the visitor actually
  // came from the directory on this site, clicking goes *back* in history
  // instead, so their filters and scroll position are still there.
  function crumbs(current) {
    return `<p class="crumbs fade"><a href="index.html" id="back-link">Wallet Directory</a> / ${esc(current)}</p>`;
  }

  function wireBackLink(root) {
    const link = root.querySelector("#back-link");
    if (!link) return;
    link.addEventListener("click", (e) => {
      let ref = null;
      try { ref = new URL(document.referrer); } catch (err) { /* no referrer */ }
      const cameFromDirectory = ref && ref.origin === location.origin &&
        /(\/|\/index\.html)$/.test(ref.pathname) && history.length > 1;
      if (cameFromDirectory) { e.preventDefault(); history.back(); }
    });
  }

  // ---- Floating tooltip for "Not supported" reasons -----------------------
  // One tooltip element for the whole page, placed with position: fixed so
  // it is never clipped by the table and always stays inside the window.
  function setupReasonTooltip(root) {
    const tip = document.createElement("div");
    tip.className = "reason-tip";
    tip.setAttribute("role", "tooltip");
    tip.id = "reason-tip";
    tip.hidden = true;
    document.body.appendChild(tip);

    let current = null;   // the link whose reason is showing

    // Show the tooltip under (or above, if there's no room) the link.
    function show(el) {
      current = el;
      tip.innerHTML = `<strong>${esc(el.dataset.wallet)} · not supported</strong>${esc(el.dataset.reason)}<span>Click to open on the wallet's page</span>`;
      tip.hidden = false;
      const r = el.getBoundingClientRect();
      const w = tip.offsetWidth, h = tip.offsetHeight, gap = 8;
      let left = r.left + r.width / 2 - w / 2;
      left = Math.max(8, Math.min(left, window.innerWidth - w - 8));   // keep on screen
      let top = r.bottom + gap;
      if (top + h > window.innerHeight - 8) top = r.top - h - gap;    // flip above
      tip.style.left = left + "px";
      tip.style.top = top + "px";
      el.setAttribute("aria-describedby", "reason-tip");
    }
    function hide() { tip.hidden = true; current = null; }

    // Event delegation: works for cells redrawn by later filter changes.
    root.addEventListener("mouseover", (e) => { const el = e.target.closest("[data-reason]"); if (el) show(el); });
    // Hide only when the pointer really leaves the link (moving onto a
    // child element inside the link also fires mouseout).
    root.addEventListener("mouseout", (e) => {
      const el = e.target.closest("[data-reason]");
      if (el && !el.contains(e.relatedTarget)) hide();
    });
    root.addEventListener("focusin", (e) => { const el = e.target.closest("[data-reason]"); if (el) show(el); });
    root.addEventListener("focusout", hide);
    window.addEventListener("scroll", hide, { passive: true });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") hide(); });
    // The table fades in as the page opens: a tooltip opened meanwhile
    // moves to where its link has come to rest.
    root.addEventListener("animationend", () => { if (current && !tip.hidden) show(current); });
  }

  // ---- Data loading -------------------------------------------------------

  async function loadData() {
    // no-cache: always ask the server so an hourly data refresh shows up.
    const res = await fetch("data.json", { cache: "no-cache" });
    if (!res.ok) throw new Error("data.json returned HTTP " + res.status);
    return res.json();
  }

  function showError(root, err) {
    root.innerHTML = `<div class="wrap state-msg">
      <p>The wallet data didn't load (${esc(err.message)}). Refresh the page, or read the same data in
      <a href="${REPO}/blob/main/WALLET_DIRECTORY.md">WALLET_DIRECTORY.md</a> on GitHub.</p></div>`;
  }

  // ========================================================================
  // PAGE 1 — Directory (index.html)
  // ========================================================================

  function directoryPage(data, root) {
    const wallets = data.wallets;
    const boolFeatures = data.features.filter((f) => f.type === "boolean");

    // Every form factor any wallet lists, in a stable order.
    const FF_ORDER = ["Browser", "Mobile", "Browser-extension", "Desktop", "Hardware"];
    const formFactors = [...new Set(wallets.flatMap((w) => textOf(w, "form_factor")))]
      .sort((a, b) => (FF_ORDER.indexOf(a) + 99) % 99 - (FF_ORDER.indexOf(b) + 99) % 99);

    // Filter state, kept in the URL (?type=Retail&ff=Mobile&need=cc_support&q=…&sort=name)
    const stateFromUrl = () => {
      const p = getParams();
      return {
        type: p.get("type") || "all",
        ff: (p.get("ff") || "").split(",").filter(Boolean),
        need: p.get("need") || "",
        q: p.get("q") || "",
        sort: p.get("sort") || "added",
      };
    };
    const state = stateFromUrl();

    // Headline numbers, all computed from the data.
    const totalProof = wallets.reduce((n, w) => n + w.counts.proof, 0);
    const totalVerified = wallets.reduce((n, w) => n + w.counts.verified, 0);

    root.innerHTML = `
      <section class="phero phero--directory"><div class="wrap">
        <span class="eyebrow fade">Wallet Directory Program</span>
        <h1 class="fade d1">Wallets that work on Canton Network, and the evidence behind every claim.</h1>
        <p class="lede fade d2">Each listing is a provider's self-attestation against the feature registry, linked to public proof and open to independent verification by anyone in the ecosystem.</p>
        <div class="ctas fade d3">
          <a class="btn btn--cta" href="matrix.html">Compare all features <span class="arr" aria-hidden="true">→</span></a>
          <a class="btn btn--ghost" href="#how">How listing works</a>
        </div>
        <div class="stats fade d3">
          <div class="stat"><b>${wallets.length}</b><span>Wallets listed</span><small>Directory · wallets/*.yaml</small></div>
          <div class="stat"><b>${boolFeatures.length}</b><span>Yes/no features in the registry</span><small>Directory · _feature_registry.yaml</small></div>
          <div class="stat"><b>${totalProof}</b><span>Claims linked to public evidence</span><small>Directory · proof links in listings</small></div>
          <div class="stat"><b>${totalVerified}</b><span>Claims independently verified</span><small>Directory · verified_by entries</small></div>
        </div>
        <p class="source fade d3">From <a href="${REPO}" target="_blank" rel="noopener">canton-foundation/wallets</a>, as of ${esc(niceDate(data.generated_at))}.</p>
      </div></section>

      <section class="wrap fade d3" aria-label="Filter wallets">
        <div class="toolbar">
          <div class="seg" role="group" aria-label="Wallet type" id="seg-type">
            ${[["all", "All wallets"], ["Retail", "Retail"], ["Enterprise", "Enterprise"]]
              .map(([v, l]) => `<button type="button" data-type="${v}">${l}</button>`).join("")}
          </div>
          <div class="toolbar-group" role="group" aria-label="Form factor" id="ff-group">
            <span class="field-label">Form factor</span>
            ${formFactors.map((f) => `<button type="button" class="toggle" data-ff="${esc(f)}">${esc(pretty(f))}</button>`).join("")}
          </div>
          <label class="field field--need">
            <span class="sr-only">Must support</span>
            <select id="need">
              <option value="">Must support: any feature</option>
              ${boolFeatures.map((f) => `<option value="${esc(f.id)}">${esc(f.name)}</option>`).join("")}
            </select>
          </label>
          <label class="field">
            ${ICON.search}<span class="sr-only">Search wallets</span>
            <input id="q" type="search" placeholder="Search by name or asset" autocomplete="off">
          </label>
          <label class="field field--sort">
            <span class="sr-only">Sort</span>
            <select id="sort">
              <option value="added">Sort: date added</option>
              <option value="name">Sort: name</option>
              <option value="claims">Sort: most features</option>
              <option value="proof">Sort: most evidence</option>
            </select>
          </label>
        </div>
        <div class="result-line"><span id="result-count" aria-live="polite"></span><button type="button" class="linkish" id="reset">Clear filters</button></div>
        <div class="cards" id="cards"></div>
      </section>

      <section class="sec" id="how"><div class="wrap">
        <div class="head rv">
          <span class="eyebrow">How listing works</span>
          <h2>How a listing earns trust</h2>
          <p>Everything lives in the public repository. No claim appears here that isn't in a pull request anyone can review.</p>
        </div>
        <ol class="steps">
          <li class="step rv"><h3>The provider self-attests</h3>
            <p>One YAML file per wallet in <code>wallets/</code>, with each claim linked to a proof document that follows the registry's suggested test.</p></li>
          <li class="step rv"><h3>A third party reproduces it</h3>
            <p>Anyone can rerun a test on MainNet and add themselves to <code>verified_by</code> with their own evidence.</p></li>
          <li class="step rv"><h3>Or shows a claim doesn't hold</h3>
            <p>A contradicting result is recorded beside the claim, so readers see both sides and the evidence for each.</p></li>
        </ol>
        <div class="ctas rv">
          <a class="btn btn--cta" href="${CONTRIBUTING}" target="_blank" rel="noopener">Read the contributing guide <span class="arr" aria-hidden="true">→</span></a>
          <a class="btn btn--ghost" href="${VERIFY_URL}" target="_blank" rel="noopener">Verify a claim</a>
        </div>
      </div></section>`;

    // Grab controls once.
    const $cards = root.querySelector("#cards");
    const $count = root.querySelector("#result-count");
    const $need = root.querySelector("#need");
    const $q = root.querySelector("#q");
    const $sort = root.querySelector("#sort");

    // Put the state into the controls (draw() sets the buttons).
    const showState = () => { $need.value = state.need; $q.value = state.q; $sort.value = state.sort; };
    showState();

    // Text a search can match: name, domain, and the assets list.
    const haystack = (w) => [w.name, domain(w.website), ...textOf(w, "assets_supported")].join(" ").toLowerCase();

    // One card's HTML.
    function card(w) {
      const types = textOf(w, "wallet_model");
      const custody = textOf(w, "custody_model");
      const form = textOf(w, "form_factor").map(pretty).join(", ");
      const deploy = textOf(w, "deployment_model").join(", ");
      const keys = KEY_FEATURES.map(([id, label]) => {
        const c = w.features[id] || { status: "none" };
        let status = '<span class="st-none">No claim</span>';
        // Say exactly what kind of "yes" it is: a third-party confirmation
        // outranks the provider's own claim.
        if (isYes(c) && (c.verified || []).length) status = `<span class="st-verified">${ICON.shield}Verified</span>`;
        else if (isYes(c)) status = `<span class="st-yes">${ICON.check}Self-attested</span>`;
        else if (c.status === "unsupported") status = '<span class="st-no">Not supported</span>';
        return `<li><span>${label}</span>${status}</li>`;
      }).join("");
      const href = `wallet.html?id=${encodeURIComponent(w.slug)}`;
      return `<article class="card">
        <div class="card-head">
          ${tile(w)}
          <div><h2><a href="${href}">${esc(w.name)}</a></h2><div class="domain">${esc(domain(w.website))}</div></div>
        </div>
        <div class="tags">${[...types, ...custody].map((t) => `<span class="chip">${esc(t)}</span>`).join("")}</div>
        <div class="form-line">${esc(form)}${deploy ? " · " + esc(deploy) : ""}</div>
        <ul class="keylist">${keys}</ul>
        <div class="card-foot"><span><strong>${w.counts.claimed}</strong> features · ${w.counts.proof} with evidence</span>
          <a class="more" href="${href}">View listing <span class="arr" aria-hidden="true">→</span></a></div>
      </article>`;
    }

    // Apply filters + sort and redraw the grid.
    function draw() {
      // Reflect state on the toggle buttons.
      root.querySelectorAll("#seg-type button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.type === state.type)));
      root.querySelectorAll("#ff-group .toggle").forEach((b) => b.setAttribute("aria-pressed", String(state.ff.includes(b.dataset.ff))));

      const q = state.q.trim().toLowerCase();
      let list = wallets.filter((w) =>
        (state.type === "all" || textOf(w, "wallet_model").includes(state.type)) &&
        (!state.ff.length || state.ff.some((f) => textOf(w, "form_factor").includes(f))) &&
        (!state.need || isYes(w.features[state.need])) &&
        (!q || haystack(w).includes(q))
      );

      // Sort a copy (data.json is already in date-added order).
      const by = {
        added: () => 0,
        name: (a, b) => a.name.localeCompare(b.name),
        claims: (a, b) => b.counts.claimed - a.counts.claimed,
        proof: (a, b) => b.counts.proof - a.counts.proof,
      }[state.sort] || (() => 0);
      list = list.slice().sort(by);

      $count.textContent = `Showing ${list.length} of ${wallets.length} wallets`;
      $cards.innerHTML = list.length
        ? list.map(card).join("")
        : `<div class="empty">No wallet matches these filters. <button type="button" class="linkish" data-reset>Clear filters</button> to see all ${wallets.length}.</div>`;

      setParams({ type: state.type === "all" ? "" : state.type, ff: state.ff, need: state.need, q: state.q, sort: state.sort === "added" ? "" : state.sort });
    }

    function reset() {
      Object.assign(state, { type: "all", ff: [], need: "", q: "", sort: "added" });
      showState();
      draw();
    }

    // Wire up controls.
    root.querySelector("#seg-type").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      state.type = b.dataset.type; draw();
    });
    root.querySelector("#ff-group").addEventListener("click", (e) => {
      const b = e.target.closest(".toggle"); if (!b) return;
      const f = b.dataset.ff;
      state.ff = state.ff.includes(f) ? state.ff.filter((x) => x !== f) : [...state.ff, f];
      draw();
    });
    $need.addEventListener("change", () => { state.need = $need.value; draw(); });
    $q.addEventListener("input", () => { state.q = $q.value; draw(); });
    $sort.addEventListener("change", () => { state.sort = $sort.value; draw(); });
    root.querySelector("#reset").addEventListener("click", reset);
    $cards.addEventListener("click", (e) => { if (e.target.closest("[data-reset]")) reset(); });

    // Back or Forward within this page (a "How listing works" jump adds a
    // history entry): show the filters of the entry returned to, so the
    // page always matches its address.
    window.addEventListener("popstate", () => {
      const next = stateFromUrl();
      if (JSON.stringify(next) === JSON.stringify(state)) return;
      Object.assign(state, next);
      showState();
      draw();
    });

    draw();
    setupReveals(root);

    // If the page was opened at #how, jump there now that it exists.
    if (location.hash === "#how") document.getElementById("how").scrollIntoView();
  }

  // ========================================================================
  // PAGE 2 — Feature matrix (matrix.html)
  // ========================================================================

  // One matrix cell for a boolean claim.
  function claimCell(w, f) {
    const c = w.features[f.id] || { status: "none" };
    const who = `${w.name}, ${f.name}`;
    let html = "";
    if (c.status === "proof") {
      html += `<a class="badge badge--proof" href="${safeUrl(c.proof_url)}" target="_blank" rel="noopener" title="Self-attested. Open the evidence." aria-label="${esc(who)}: self-attested, open evidence">${ICON.check}</a>`;
    } else if (c.status === "attested") {
      html += `<span class="badge badge--attested" title="Self-attested, no evidence linked" role="img" aria-label="${esc(who)}: self-attested, no evidence linked">${ICON.check}</span>`;
    } else if (c.status === "unsupported") {
      // Hover/focus shows the reason (see setupReasonTooltip); click opens
      // the wallet's page scrolled to this feature, where the reason is shown.
      const href = `wallet.html?id=${encodeURIComponent(w.slug)}#f-${encodeURIComponent(f.id)}`;
      return `<a class="unsup" href="${href}" data-reason="${esc(c.reason)}" data-wallet="${esc(w.name)}">Not supported<span class="sr-only">. Reason: ${esc(c.reason)}</span></a>`;
    } else {
      return `<span class="nil" role="img" aria-label="${esc(who)}: no claim">—</span>`;
    }
    // Third-party results sit next to the claim.
    (c.verified || []).forEach((v) => {
      html += `<a class="badge badge--verified" href="${safeUrl(v.url)}" target="_blank" rel="noopener" title="Verified by ${esc(v.by)}" aria-label="Verified by ${esc(v.by)}">${ICON.shield}</a>`;
    });
    (c.disputed || []).forEach((v) => {
      html += `<a class="badge badge--disputed" href="${safeUrl(v.url)}" target="_blank" rel="noopener" title="Disputed by ${esc(v.by)}" aria-label="Disputed by ${esc(v.by)}">${ICON.cross}</a>`;
    });
    return `<span class="cell-stack">${html}</span>`;
  }

  function matrixPage(data, root) {
    // View state, kept in the URL (?view=all&diff=1&type=Retail&w=dfns,send)
    const stateFromUrl = () => {
      const p = getParams();
      return {
        view: p.get("view") === "all" ? "all" : "primary",       // primary | all
        diff: p.get("diff") === "1",                             // only rows that differ
        type: p.get("type") || "all",                            // Retail | Enterprise | all
        pick: (p.get("w") || "").split(",").filter(Boolean),     // specific wallets (from Compare)
      };
    };
    const state = stateFromUrl();

    root.innerHTML = `
      <section class="phero"><div class="wrap wrap--wide">
        ${crumbs("Feature matrix")}
        <h1 class="fade d1">Feature matrix</h1>
        <p class="lede fade d2">Every cell is a claim from the wallet's own listing. Select a check mark to open the evidence it links to, or "Not supported" to read the wallet's reason.</p>
      </div></section>
      <div class="wrap wrap--wide fade d3">
        <div class="matrix-controls">
          <div class="seg" role="group" aria-label="Features shown" id="seg-view">
            <button type="button" data-view="primary">Primary features</button>
            <button type="button" data-view="all">All features</button>
          </div>
          <div class="seg" role="group" aria-label="Wallet type" id="seg-type">
            <button type="button" data-type="all">All wallets</button>
            <button type="button" data-type="Retail">Retail</button>
            <button type="button" data-type="Enterprise">Enterprise</button>
          </div>
          <button type="button" class="toggle" id="diff">Only show differences</button>
          <span id="pick-note" class="pick-note"></span>
        </div>
        <div class="legend" aria-label="Legend">
          <span><span class="badge badge--sm badge--proof">${ICON.check}</span>Self-attested, evidence linked</span>
          <span><span class="badge badge--sm badge--attested">${ICON.check}</span>Self-attested, no evidence linked</span>
          <span><span class="badge badge--sm badge--verified">${ICON.shield}</span>Verified by a third party</span>
          <span><span class="badge badge--sm badge--disputed">${ICON.cross}</span>Disputed by a third party</span>
          <span><span class="unsup">Not supported</span>Wallet says no, with a reason</span>
          <span><span class="nil">—</span>No claim either way</span>
        </div>
        <div class="table-box" id="table-box"><table class="matrix" id="matrix"></table></div>
        <p class="note">Built from <code>wallets/*.yaml</code> and <code>wallets/_feature_registry.yaml</code>. The same data as <a href="${REPO}/blob/main/WALLET_DIRECTORY.md" target="_blank" rel="noopener">WALLET_DIRECTORY.md</a>.</p>
      </div>`;

    const $table = root.querySelector("#matrix");

    function draw() {
      root.querySelectorAll("#seg-view button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === state.view)));
      root.querySelectorAll("#seg-type button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.type === state.type)));
      root.querySelector("#diff").setAttribute("aria-pressed", String(state.diff));

      // Which wallets are columns.
      let cols = data.wallets.filter((w) => state.type === "all" || textOf(w, "wallet_model").includes(state.type));
      if (state.pick.length) cols = cols.filter((w) => state.pick.includes(w.slug));
      root.querySelector("#pick-note").innerHTML = state.pick.length
        ? `Comparing ${cols.map((w) => esc(w.name)).join(" and ")} · <button type="button" class="linkish" id="show-all">Show all wallets</button>` : "";

      // Which features are rows.
      let feats = data.features.filter((f) => state.view === "all" || f.primary);
      if (state.diff) {
        // Keep a row only if the visible wallets don't all say the same thing.
        feats = feats.filter((f) => {
          const keys = cols.map((w) => {
            const c = w.features[f.id];
            return f.type === "freetext" ? (c.values || []).join("|") : (isYes(c) ? "yes" : c.status);
          });
          return new Set(keys).size > 1;
        });
      }

      const colspan = cols.length + 1;
      let html = `<thead><tr><th scope="col" class="feat-col">Feature</th>${cols.map((w) => `
        <th scope="col"><a class="wallet-head" href="wallet.html?id=${encodeURIComponent(w.slug)}">
          ${tile(w)}
          <b>${esc(w.name)}</b><small>${esc(textOf(w, "wallet_model").join(" · "))}</small></a></th>`).join("")}
        </tr></thead><tbody>`;

      let section = null, category = null;
      feats.forEach((f) => {
        // In the "all" view, label the two halves like WALLET_DIRECTORY.md.
        const sec = f.primary ? "Primary Canton Network features" : "Other features";
        if (state.view === "all" && sec !== section) {
          section = sec;
          html += `<tr class="section-row"><th colspan="${colspan}" scope="colgroup">${sec}</th></tr>`;
        }
        if (f.category !== category) {
          category = f.category;
          html += `<tr class="cat-row"><th colspan="${colspan}" scope="colgroup">${esc(category)}</th></tr>`;
        }
        html += `<tr><th scope="row">${esc(f.name)}<div class="feat-id">${esc(f.id)}</div></th>`;
        cols.forEach((w) => {
          if (f.type === "freetext") {
            const vals = textOf(w, f.id);
            html += vals.length ? `<td class="text-cell">${esc(vals.join(", "))}</td>` : `<td><span class="nil">—</span></td>`;
          } else {
            html += `<td>${claimCell(w, f)}</td>`;
          }
        });
        html += "</tr>";
      });

      if (!feats.length) html += `<tr><th colspan="${colspan}" scope="row" class="empty-row">These wallets give the same answer on every feature in this view.</th></tr>`;
      if (!cols.length) html = `<tbody><tr><th scope="row" class="empty-row">No wallets match. Choose "All wallets".</th></tr>`;
      $table.innerHTML = html + "</tbody>";

      fitTable();
      setParams({ view: state.view === "all" ? "all" : "", diff: state.diff, type: state.type === "all" ? "" : state.type, w: state.pick });
    }

    // Only when the table is wider than the page (small screens) does the box
    // become a horizontal scroller. Otherwise it stays a normal block, so the
    // browser window is the one and only vertical scrollbar, and the header
    // row sticks to the top of the window.
    const $box = root.querySelector("#table-box");
    function fitTable() {
      $box.classList.remove("is-scroll");
      const tooWide = $table.scrollWidth > $box.clientWidth + 1;
      $box.classList.toggle("is-scroll", tooWide);
      if (tooWide) { $box.tabIndex = 0; $box.setAttribute("aria-label", "Feature matrix, scrolls sideways"); }
      else { $box.removeAttribute("tabindex"); $box.removeAttribute("aria-label"); }
    }
    window.addEventListener("resize", fitTable);

    // Controls.
    root.querySelector("#seg-view").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.view = b.dataset.view; draw(); } });
    root.querySelector("#seg-type").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.type = b.dataset.type; draw(); } });
    root.querySelector("#diff").addEventListener("click", () => { state.diff = !state.diff; draw(); });
    root.querySelector("#pick-note").addEventListener("click", (e) => { if (e.target.id === "show-all") { state.pick = []; draw(); } });

    // Back or Forward within this page (the skip link adds a history
    // entry): show the view of the entry returned to, so the page always
    // matches its address. draw() sets every control from the state.
    window.addEventListener("popstate", () => {
      const next = stateFromUrl();
      if (JSON.stringify(next) === JSON.stringify(state)) return;
      Object.assign(state, next);
      draw();
    });

    wireBackLink(root);
    setupReasonTooltip(root);
    draw();
  }

  // ========================================================================
  // PAGE 3 — Wallet profile (wallet.html?id=<slug>)
  // ========================================================================

  function walletPage(data, root) {
    const slug = getParams().get("id");
    const w = data.wallets.find((x) => x.slug === slug);

    // Unknown or missing id: a page hero pointing back to the directory,
    // like the CF site's 404 page.
    if (!w) {
      document.title = "Wallet not found — Canton Wallet Directory";
      const what = slug ? `No listing matches "${esc(slug)}".` : "The link doesn't name a wallet.";
      root.innerHTML = `
        <section class="phero"><div class="wrap">
          ${crumbs("Not found")}
          <h1 class="fade d1">Wallet not found</h1>
          <p class="lede fade d2">${what} Check the link, or find the wallet in the directory.</p>
          <div class="ctas fade d3"><a class="btn btn--cta" href="index.html">Browse the directory <span class="arr" aria-hidden="true">→</span></a></div>
        </div></section>`;
      wireBackLink(root);
      return;
    }
    document.title = `${w.name} — Canton Wallet Directory`;

    const tags = [...textOf(w, "wallet_model"), ...textOf(w, "custody_model"), ...textOf(w, "form_factor").map(pretty), ...textOf(w, "deployment_model")];

    // Freetext details for the sidebar (skip the Wallet Type ones: they're tags).
    const facts = data.features
      .filter((f) => f.type === "freetext" && f.category !== "Wallet Type")
      .map((f) => [f.name, textOf(w, f.id)])
      .filter(([, v]) => v.length);

    // Boolean features grouped by category, in registry order.
    const groups = [];
    data.features.filter((f) => f.type === "boolean").forEach((f) => {
      let g = groups[groups.length - 1];
      if (!g || g.title !== f.category) groups.push((g = { title: f.category, rows: [] }));
      g.rows.push(f);
    });

    // One feature row in the main list.
    function row(f) {
      const c = w.features[f.id] || { status: "none" };
      const pills = [];
      if (c.status === "proof") pills.push(`<span class="pill pill--proof">${ICON.check}Self-attested</span>`);
      if (c.status === "attested") pills.push(`<span class="pill pill--attested">${ICON.check}Self-attested</span>`);
      if (c.status === "unsupported") pills.push('<span class="pill pill--unsupported">Not supported</span>');
      if (c.status === "none") pills.push('<span class="pill pill--none">No claim</span>');
      (c.verified || []).forEach((v) => pills.push(`<span class="pill pill--verified">${ICON.shield}Verified by ${esc(v.by)}</span>`));
      (c.disputed || []).forEach((v) => pills.push(`<span class="pill pill--disputed">${ICON.cross}Disputed by ${esc(v.by)}</span>`));
      if (isYes(c) && !f.self_attested_only && !(c.verified || []).length && !(c.disputed || []).length) {
        pills.push('<span class="pill pill--pending">Not yet verified</span>');
      }

      // Links under the row.
      const links = [];
      if (c.status === "proof") links.push(`<a href="${safeUrl(c.proof_url)}" target="_blank" rel="noopener">Open evidence</a>`);
      (c.verified || []).concat(c.disputed || []).forEach((v) => {
        if (v.url) links.push(`<a href="${safeUrl(v.url)}" target="_blank" rel="noopener">${esc(v.by)}'s evidence</a>`);
      });
      if (isYes(c) && !f.self_attested_only) links.push(`<a class="is-quiet" href="${VERIFY_URL}" target="_blank" rel="noopener">Verify this claim</a>`);
      if (f.self_attested_only && isYes(c)) links.push('<span class="is-quiet">General capability, self-attested only</span>');

      // id="f-<feature>" lets the matrix link straight to this row.
      return `<div class="feature-row" id="f-${esc(f.id)}">
        <div class="feature-top">
          <div><div class="name">${esc(f.name)}</div><div class="fid">${esc(f.id)}</div></div>
          <div class="pills">${pills.join("")}</div>
        </div>
        ${c.status === "unsupported" ? `<p class="reason">${esc(c.reason)}</p>` : ""}
        ${links.length ? `<div class="row-links">${links.join("")}</div>` : ""}
        ${f.suggested_test ? `<details class="test"><summary>Suggested test</summary><p>${esc(f.suggested_test)}</p></details>` : ""}
      </div>`;
    }

    const others = data.wallets.filter((x) => x.slug !== w.slug);
    // The listing's file in canton-foundation/wallets (e.g. "dfns.yaml"):
    // the source of every number on this page.
    const file = String(w.source_url || "").split("/").pop() || w.slug + ".yaml";
    // In the stat cards the name goes to the line below "This listing ·"
    // whole, if it fits on one line of the narrowest card (190px wide: about
    // 21 characters of the 11px mono). A longer name wraps like ordinary
    // text, which takes fewer lines.
    const fileCaption = file.length <= 21 ? `<span class="file">${esc(file)}</span>` : esc(file);

    root.innerHTML = `
      <section class="phero"><div class="wrap">
        ${crumbs(w.name)}
        <div class="profile-head fade d1">
          <div class="profile-id">
            ${tile(w)}
            <div><h1>${esc(w.name)}</h1>
              <div class="profile-meta">
                ${w.website ? `<a href="${safeUrl(w.website)}" target="_blank" rel="noopener">${esc(domain(w.website))}</a>` : ""}
                ${w.added ? `<span>Listed ${esc(niceDate(w.added))}</span>` : ""}
              </div></div>
          </div>
          <div class="ctas">
            ${w.website ? `<a class="btn btn--cta" href="${safeUrl(w.website)}" target="_blank" rel="noopener">Visit wallet <span class="arr" aria-hidden="true">→</span></a>` : ""}
            <a class="btn btn--ghost" href="${safeUrl(w.source_url)}" target="_blank" rel="noopener">View listing source</a>
          </div>
        </div>
        <div class="tags profile-tags fade d2">${tags.map((t) => `<span class="chip">${esc(t)}</span>`).join("")}</div>
        <div class="stats stats--sm profile-stats fade d3">
          <div class="stat"><b>${w.counts.claimed}</b><span>Features attested</span><small>This listing · ${fileCaption}</small></div>
          <div class="stat"><b>${w.counts.proof}</b><span>Linked to evidence</span><small>This listing · ${fileCaption}</small></div>
          <div class="stat"><b>${w.counts.verified}</b><span>Third-party verified</span><small>This listing · ${fileCaption}</small></div>
          <div class="stat"><b>${w.counts.unsupported}</b><span>Declared not supported</span><small>This listing · ${fileCaption}</small></div>
        </div>
        <p class="source fade d3">From <a href="${safeUrl(w.source_url)}" target="_blank" rel="noopener">${esc(file)}</a> in canton-foundation/wallets, as of ${esc(niceDate(data.generated_at))}.</p>
      </div></section>

      <div class="wrap">
        <div class="profile-body">
          <div class="profile-main">
            ${groups.map((g) => `<section class="rv"><h2 class="group-title">${esc(g.title)}</h2>
              <div class="feature-list">${g.rows.map(row).join("")}</div></section>`).join("")}
          </div>
          <aside class="profile-side">
            ${facts.length ? `<div class="panel rv"><h2>At a glance</h2><dl>
              ${facts.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v.join(", "))}</dd></div>`).join("")}
              ${w.contact ? `<div><dt>Contact</dt><dd>${/@/.test(w.contact) && !/\s/.test(w.contact) ? `<a href="mailto:${esc(w.contact)}">${esc(w.contact)}</a>` : esc(w.contact)}</dd></div>` : ""}
            </dl></div>` : ""}
            <div class="panel panel--accent rv">
              <h2>Tested this wallet yourself?</h2>
              <p>Rerun any suggested test on MainNet and open a pull request adding your evidence. Confirming or contradicting a claim both help.</p>
              <div class="stack">
                <a class="btn btn--cta" href="${VERIFY_URL}" target="_blank" rel="noopener">Submit a verification <span class="arr" aria-hidden="true">→</span></a>
                <a class="btn btn--ghost" href="${REPO}/issues/new?title=${encodeURIComponent("Discrepancy: " + w.name)}" target="_blank" rel="noopener">Report a discrepancy</a>
              </div>
            </div>
            <form class="panel compare-form rv" action="matrix.html" method="get">
              <label for="compare">Compare ${esc(w.name)} with</label>
              <div class="field"><select id="compare">${others.map((o) => `<option value="${esc(o.slug)}">${esc(o.name)}</option>`).join("")}</select></div>
              <input type="hidden" name="view" value="all">
              <input type="hidden" name="w" id="compare-w">
              <button type="submit" class="btn btn--ghost">Open side-by-side <span class="arr" aria-hidden="true">→</span></button>
            </form>
          </aside>
        </div>
      </div>`;

    wireBackLink(root);
    setupReveals(root);

    // Arrived from a "Not supported" link (wallet.html?id=x#f-feature)? The
    // rows are drawn after the page loads, so the browser can't jump there by
    // itself: scroll to the row and highlight it. Its section is shown at
    // once, without the rise-in, so the jump lands exactly on the row.
    if (location.hash.startsWith("#f-")) {
      let id = "";
      try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { /* garbled link: no jump */ }
      const target = id && document.getElementById(id);
      if (target) {
        const block = target.closest(".rv");
        if (block) { block.style.transition = "none"; block.classList.add("is-in"); }
        target.classList.add("is-target");
        target.scrollIntoView({ block: "center" });
      }
    }

    // Compare form: send both slugs to the matrix as ?w=a,b
    const $sel = root.querySelector("#compare");
    const $w = root.querySelector("#compare-w");
    const sync = () => { $w.value = w.slug + "," + $sel.value; };
    $sel.addEventListener("change", sync);
    sync();
  }

  // ---- Boot ---------------------------------------------------------------

  async function boot() {
    const page = document.body.dataset.page;
    const root = document.getElementById("main");
    renderHeader(page);
    setupNav();
    setupThemeToggle();
    setupSpotlight();
    try {
      const data = await loadData();
      renderFooter(data);
      if (page === "directory") directoryPage(data, root);
      else if (page === "matrix") matrixPage(data, root);
      else if (page === "wallet") walletPage(data, root);
    } catch (err) {
      renderFooter(null);
      showError(root, err);
      console.error(err);
    }
  }

  boot();
})();
