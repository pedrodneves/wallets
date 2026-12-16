# wallets.canton.foundation

Public website for the Canton Foundation **Wallet Directory Program**.
All content comes from [canton-foundation/wallets](https://github.com/canton-foundation/wallets);
this repo only holds the site that displays it.

| Page | File | What it does |
|---|---|---|
| Directory | `index.html` | Wallet cards with filters (type, form factor, required feature, search, sort) and the "How listing works" section |
| Feature matrix | `matrix.html` | Every wallet × every feature, with evidence links, primary/all views, "only differences", and side-by-side compare |
| Wallet profile | `wallet.html?id=<slug>` | One wallet's claims, reasons, evidence and suggested tests |

Filters are kept in the URL, so any filtered view can be shared as a link.

The look follows the Canton Foundation site theme: IBM Plex Sans and Plex Mono, white primary buttons, lilac for labels and for links in running text, and Canton Yellow kept for the "List your wallet" button and the small diamond markers. Dark is the default, as on the CF site; the Dark | Light switch in the nav switches to the Canton Foundation light palette (Canton White, with a deeper purple, `#6A3FE0`, for links, labels and statuses), and the choice is remembered in the browser (`localStorage` key `wallets-theme`). Colours, radii and type sizes are the tokens in `:root` (dark) and `:root[data-theme="light"]` in `assets/styles.css`.

## Files

```
index.html  matrix.html  wallet.html   page shells (all drawing happens in app.js)
assets/styles.css                     theme tokens in :root + all styles
assets/app.js                         loads data.json and renders each page
assets/theme.js                       applies the saved light/dark choice before the page paints
assets/Canton-Foundation-Logo-Yellow.png  CF logo with the yellow C and white wordmark, shown in the dark theme
assets/Canton-Foundation-Logo-Dark.svg    CF's Dark logo (black lines in the C), shown in the light theme and in print
assets/favicon-cf.png                 favicon, the "CF" mark (same file as the CF Development Fund dashboard)
assets/favicon.png                    square Canton "C", used as the home-screen icon
assets/fonts/                         IBM Plex Sans + Mono (woff2) and their licence, OFL.txt
assets/logos/                         wallet logos, named by listing slug (see below)
assets/logos/logos.json               which logo belongs to which listing
data.json                             generated, do not edit by hand
scripts/build_data.py                 wallets repo YAML (+ logos.json) -> data.json
scripts/fetch_logos.py                keeps each listing's logo up to date
.github/workflows/sync-data.yml       scheduled refresh of data.json and logos
CNAME                                 wallets.canton.foundation
.nojekyll                             serve files as-is
```

## Updating the data

Automatic: the **Sync wallet data** action is scheduled hourly (GitHub often runs it only every few hours), and also runs whenever a logo is added or changed in `assets/logos/`. It commits only when canton-foundation/wallets or a logo changed (`data.json` records the wallets repo's commit, which the site's footer shows). Run it any time from the Actions tab.

By hand:

```bash
git clone https://github.com/canton-foundation/wallets _wallets_src
pip install pyyaml pillow
python3 scripts/build_data.py --src _wallets_src --out data.json --fetch-logos
```

Leave out `--fetch-logos` (and Pillow) to rebuild with the logos already here, without bringing in or looking up new ones.

## Wallet logos

Each wallet's tile shows its own app icon from `assets/logos/`. `assets/logos/logos.json` says which file belongs to which listing (by its `wallet-name`), and `build_data.py` copies that into `data.json`. Each logo URL ends in a fingerprint of the file, so a replaced logo is never served stale from a cache.

The sync action keeps every listing's logo up to date (`scripts/fetch_logos.py`). For each listing it takes the first of these:

1. **The wallet's own logo**, sent with its listing as `logos/<wallet-name>.png` in [canton-foundation/wallets](https://github.com/canton-foundation/wallets) (see "Your logo" in its `CONTRIBUTING.md`). It is used at the next sync after it is merged or changed there, and replaces any other logo the listing had here.
2. **A logo set in this repo**: a file named after the listing, `assets/logos/<wallet-name>.png` (or `.svg`, `.webp`, `.jpg`), or an entry in `logos.json`. Add or replace one with a pull request here; it goes live a minute or two after the merge. The web lookup never overwrites it. A listing with an entry in `logos.json` (every logo the sync adds gets one) shows the file its entry names: to change that logo, replace the file under the same name, or change the entry's `src` in the same pull request.
3. **Otherwise, one looked up on the web**: the icon of the App Store or Google Play app the wallet's website links to, then the icons the website itself declares (apple-touch-icon, web app manifest, favicon), then its Chrome Web Store extension, then a square preview image. A store app counts if it has the wallet's name, if the website is its store page, or if it links back to the website. When the website is one page of a bigger site (like `example.com/wallet`), an app that only links back to that site is more likely the company's other product, so it is tried last. A website that is a page on a shared platform (GitHub, Telegram, a store) doesn't lend the platform's icons. The icon must really be at least 120 px (not a smaller one enlarged), and SVG icons are skipped because an SVG can carry script.

Logos from 1 and 3 are saved as 256 × 256 PNGs; one with a transparent background first gets a solid square behind it. `logos.json` records where each came from (`source`) and when (`fetched`), and the action's run summary lists what changed. A listing with no usable logo keeps its two-letter monogram, and the next run tries again. The logo step has time limits (10 minutes at most in all), so a slow website never holds up the data: `data.json` is written either way, and what didn't finish is tried on the next run.

A file named after the listing is shown as an app icon that fills the whole tile. File names may only use letters, digits, `.`, `_` and `-`. For anything else, give it an entry in `logos.json`:

```json
"<wallet-name>": {"src": "<file>", "fill": true}
```

`fill` means an app icon that covers the whole tile. Leave it out for a bare mark, which sits inset on the lilac tile, and add `"on_light": "<file>"` if the mark needs a second version for the light theme. To keep the monogram for a listing, whatever it sends, set its entry to `null`.

To see what the web lookup would pick, without changing anything here:

```bash
pip install pillow
python3 scripts/fetch_logos.py --only <wallet-name> --force --out-dir /tmp/logos
```

## Testing locally

`fetch()` doesn't work from `file://`, so serve the folder:

```bash
python3 -m http.server 8000
# open http://localhost:8000
```

After changing `styles.css`, `app.js` or `theme.js`, bump the `?v=` number (currently 18) in the three HTML files so browsers fetch the new version. The two CF logo paths in `app.js` (`LOGO`) carry the same number: bump it there as well when you replace a CF logo file. Wallet logos don't need this: rebuilding `data.json` updates their fingerprints.

Each page starts with a Content-Security-Policy (a meta tag, because GitHub Pages can't send headers): scripts, styles, fonts, images and data may only come from this site, and inline scripts and `style="…"` attributes are blocked. Keep scripts in files under `assets/` and style through `styles.css`; anything loaded from another site must be added to the policy in all three pages.
