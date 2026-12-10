#!/usr/bin/env python3
"""
build_data.py -- turns the canton-foundation/wallets repo into data.json
for the wallets.canton.foundation site.

What it reads (from a local checkout of canton-foundation/wallets):
    wallets/_feature_registry.yaml   -> the list of features + categories
    wallets/*.yaml                   -> one listing per wallet provider
    logos/<wallet-name>.png          -> a wallet's own logo (with --fetch-logos)

What it also reads (from this repo):
    assets/logos/logos.json          -> which logo file belongs to which wallet
    assets/logos/<wallet-name>.*     -> a wallet's logo, when logos.json has no entry

What it writes:
    data.json                        -> everything the site's JavaScript needs

The status rules copy scripts/generate_table.py in the wallets repo exactly,
so the website always says the same thing as WALLET_DIRECTORY.md:
    supported: true + proof            -> "proof"       (evidence linked)
    supported: true, no proof          -> "attested"    (claim only)
    supported: true, self_attested_only-> "attested"    (no proof mechanism)
    supported: false + reason          -> "unsupported" (wallet says no)
    anything else                      -> "none"        (no claim either way)

Usage:
    python3 scripts/build_data.py --src ../wallets --out data.json
    python3 scripts/build_data.py --src ../wallets --out data.json --fetch-logos
        (first brings in logos sent with listings and looks one up for every
        wallet without one: see fetch_logos.py. That gets 10 minutes at
        most; data.json is written either way.)
"""

import argparse          # reads command-line options (--src, --out)
import datetime          # timestamps the build
import glob              # finds every wallets/*.yaml file
import hashlib           # fingerprints logo files for their URLs
import json              # writes data.json
import os                # path handling
import re                # checks logo file names
import subprocess        # asks git for the source commit hash; runs fetch_logos.py
import sys               # runs fetch_logos.py with this same Python
import tempfile          # hands fetch_logos.py the wallet list

import yaml              # PyYAML: pip install pyyaml

# Base URL used to turn repo-relative paths (proofs/..., wallets/...) into
# clickable GitHub links on the website.
REPO_URL = "https://github.com/canton-foundation/wallets"
BLOB_URL = REPO_URL + "/blob/main/"

# These categories make up the "Primary features" view, matching the first
# table in WALLET_DIRECTORY.md. Everything else is "Other features".
PRIMARY_CATEGORIES = {
    "Wallet Type",
    "Canton Coin",
    "Token Standard",
    "dApp Connectivity (CIP-103)",
}

# This repo's assets/logos/: the logo files and logos.json. A file named
# <slug>.<one of these> there is that wallet's logo, unless logos.json says
# otherwise.
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
LOGOS_DIR = os.path.normpath(os.path.join(SCRIPTS_DIR, os.pardir, "assets", "logos"))
LOGO_TYPES = ("png", "svg", "webp", "jpg", "jpeg")
# A logo's file name: what the site's app.js accepts.
LOGO_FILE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*")
# Wallet names fetch_logos.py saves files for (<slug>.png).
SAFE_SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")
# The longest --fetch-logos may take before it is stopped.
LOGO_TIME = 10 * 60


def to_url(path):
    """Turn a repo-relative path into a full GitHub URL.
    Paths that are already full URLs are returned unchanged."""
    if not path:
        return None
    if str(path).startswith("http"):
        return path
    return BLOB_URL + str(path).lstrip("./")


def clean_name(name):
    """Feature names may contain a manual '<br>' meant for the markdown
    table. The website wraps text itself, so swap it for a space."""
    return " ".join(str(name).replace("<br>", " ").split())


def load_registry(src):
    """Read the feature registry and return a clean list of features,
    in registry order, each tagged as primary or not."""
    with open(os.path.join(src, "wallets", "_feature_registry.yaml")) as f:
        raw = yaml.safe_load(f)

    features = []
    for item in raw.get("features", []):
        features.append({
            "id": item["id"],
            "name": clean_name(item["name"]),
            "category": item["category"],
            "type": item["type"],                         # boolean | freetext
            "self_attested_only": bool(item.get("self_attested_only")),
            "suggested_test": " ".join((item.get("suggested_test") or "").split()) or None,
            "primary": item["category"] in PRIMARY_CATEGORIES,
        })
    return features


def boolean_claim(value, feature):
    """Convert one wallet's boolean feature entry into a website-ready
    object: status, links, reason and third-party results."""
    # Nothing written for this feature -> no claim either way.
    if not isinstance(value, dict):
        return {"status": "none"}

    # Said no. Only counts as "Not supported" when a reason is given;
    # a bare supported:false is treated as no claim (same as the repo).
    if not value.get("supported"):
        reason = value.get("reason")
        if reason:
            return {"status": "unsupported", "reason": reason}
        return {"status": "none"}

    # Generic capabilities with no on-network test: a plain claim.
    if feature["self_attested_only"]:
        return {"status": "attested"}

    # Split third-party results into confirmations and disputes.
    verified, disputed = [], []
    for v in value.get("verified_by") or []:
        entry = {"by": v.get("by", "unknown"), "date": v.get("date"), "url": to_url(v.get("proof"))}
        if v.get("result") == "unsupported":
            disputed.append(entry)
        else:
            verified.append(entry)

    proof_url = to_url(value.get("proof"))
    return {
        "status": "proof" if proof_url else "attested",
        "proof_url": proof_url,
        "verified": verified,
        "disputed": disputed,
    }


def freetext_value(value):
    """Freetext features can be a string or a list. Always return a list
    of strings (empty list when missing) so the JS has one shape."""
    if value in (None, "", []):
        return []
    if isinstance(value, list):
        return [str(v) for v in value if v not in (None, "")]
    return [str(value)]


def load_wallets(src, features):
    """Read every wallet listing and normalise its features."""
    wallets = []
    for path in sorted(glob.glob(os.path.join(src, "wallets", "*.yaml"))):
        base = os.path.basename(path)
        # Skip the registry and the blank template.
        if base.startswith("_") or base.upper().startswith("TEMPLATE"):
            continue
        with open(path) as f:
            raw = yaml.safe_load(f) or {}

        raw_features = raw.get("features") or {}
        claims = {}
        for feat in features:
            value = raw_features.get(feat["id"])
            if feat["type"] == "freetext":
                claims[feat["id"]] = {"status": "text", "values": freetext_value(value)}
            else:
                claims[feat["id"]] = boolean_claim(value, feat)

        # Quick counts used on cards and the profile header.
        bools = [c for c in claims.values() if c["status"] != "text"]
        counts = {
            "claimed": sum(c["status"] in ("proof", "attested") for c in bools),
            "proof": sum(c["status"] == "proof" for c in bools),
            "unsupported": sum(c["status"] == "unsupported" for c in bools),
            "verified": sum(bool(c.get("verified")) for c in bools),
            "disputed": sum(bool(c.get("disputed")) for c in bools),
        }

        slug = raw.get("wallet-name") or base[:-5]   # file name without .yaml
        wallets.append({
            "slug": slug,
            "name": raw.get("name", slug),
            "website": raw.get("website"),
            "contact": raw.get("contact"),
            "added": str(raw.get("added")) if raw.get("added") else None,
            "source_url": to_url(f"wallets/{base}"),
            "logo": None,                            # filled in by add_logos()
            "features": claims,
            "counts": counts,
        })

    # Same order as WALLET_DIRECTORY.md: date added, then name.
    wallets.sort(key=lambda w: (w["added"] or "9999-99-99", w["name"].lower()))
    return wallets


def update_logos(wallets, logos_dir, src):
    """Bring the wallets' logos up to date with fetch_logos.py: bring in the
    logos sent with listings (src/logos/), and look one up for every wallet
    that has none. It runs on its own and is stopped after LOGO_TIME, so it
    never stops the build: whatever it doesn't get done now is tried again
    on the next run."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"wallets": wallets}, f)
    command = [sys.executable, "-B", "-u", os.path.join(SCRIPTS_DIR, "fetch_logos.py"),
               "--data", f.name, "--logos", logos_dir, "--src", src]
    sys.stdout.flush()
    try:
        done = subprocess.run(command, timeout=LOGO_TIME)
        if done.returncode:
            print(f"Logo update failed (exit {done.returncode}), building with the logos there are")
    except subprocess.TimeoutExpired:
        print(f"Logo update stopped after {LOGO_TIME // 60} minutes, building with the logos there are")
    finally:
        os.remove(f.name)
        # Files fetch_logos.py left half-written if it was stopped.
        slugs = [w["slug"] for w in wallets if isinstance(w["slug"], str) and SAFE_SLUG.fullmatch(w["slug"])]
        for name in ["logos.json"] + [f"{slug}.png" for slug in slugs]:
            if os.path.isfile(os.path.join(logos_dir, name + ".tmp")):
                os.remove(os.path.join(logos_dir, name + ".tmp"))


def add_logos(wallets, logos_dir):
    """Give each wallet its logo, or None: its entry in
    assets/logos/logos.json, or else a file named after it
    (assets/logos/<slug>.png, .svg, ...), shown as an app icon filling its
    tile. An entry of null keeps the monogram. If the file an entry names
    can't be used, a file named after the wallet is, if there is one. Any
    problem is printed and, on GitHub, listed in the run summary.

    Each file's URL ends in ?v=<fingerprint of the file>, so a replaced logo
    is never served stale from a cache."""
    try:
        with open(os.path.join(logos_dir, "logos.json"), encoding="utf-8") as f:
            manifest = json.load(f)
    except FileNotFoundError:
        manifest = {}

    def url(file):
        """assets/logos/<file>?v=<fingerprint>; ValueError if it can't be used."""
        if not isinstance(file, str) or not LOGO_FILE.fullmatch(file):
            raise ValueError(f"not a file name in assets/logos/ (letters, digits, . _ - only): {file!r}")
        try:
            with open(os.path.join(logos_dir, file), "rb") as f:
                fingerprint = hashlib.sha256(f.read()).hexdigest()[:10]
        except OSError as e:
            raise ValueError(f"can't read assets/logos/{file} ({e.strerror or type(e).__name__})") from None
        return f"assets/logos/{file}?v={fingerprint}"

    problems = []
    for w in wallets:
        slug = w["slug"]
        if not isinstance(slug, str):
            continue                     # a wallet-name that isn't text gets no logo
        # A file named after the wallet; url() reports it if its name can't be used.
        named = next((f"{slug}.{kind}" for kind in LOGO_TYPES if not any(c in slug for c in "/\\")
                      and os.path.isfile(os.path.join(logos_dir, f"{slug}.{kind}"))), None)
        entry = manifest.get(slug, {"src": named, "fill": True} if named else None)
        if entry is None:
            continue                     # no logo, or set to keep its monogram
        try:
            if not isinstance(entry, dict):
                raise ValueError(f"its logos.json entry is not an object: {json.dumps(entry)[:80]}")
            logo = {"src": url(entry.get("src")), "fill": bool(entry.get("fill"))}
        except ValueError as e:
            if named and not (isinstance(entry, dict) and entry.get("src") == named):
                try:
                    w["logo"] = {"src": url(named), "fill": True}
                    problems.append(f"{slug}: {e}; used {named} instead")
                except ValueError as e2:
                    problems.append(f"{slug}: left out: {e}; {e2}")
            else:
                problems.append(f"{slug}: left out: {e}")
            continue
        if entry.get("on_light"):
            try:
                logo["on_light"] = url(entry["on_light"])
            except ValueError as e:
                problems.append(f"{slug}: light-theme version left out: {e}")
        w["logo"] = logo

    # Printable ASCII only: the text has wallet and file names from elsewhere,
    # and must never pass for a GitHub workflow command.
    problems = [re.sub(r"[^\x20-\x7e]", "?", p).replace("##[", "# #[") for p in problems]
    for problem in problems:
        print(f"Logo for {problem}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if problems and summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### Logo problems\n\n")
            for problem in problems:
                f.write("- `" + problem.replace("`", "'") + "`\n")
            f.write("\n")


def source_commit(src):
    """Short commit hash of the wallets checkout, or None if unavailable."""
    try:
        out = subprocess.run(["git", "-C", src, "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--src", default="_wallets_src", help="path to a canton-foundation/wallets checkout")
    parser.add_argument("--out", default="data.json", help="where to write the JSON")
    parser.add_argument("--logos", default=LOGOS_DIR, help="folder with the wallet logos and logos.json")
    parser.add_argument("--fetch-logos", action="store_true",
                        help="first bring in logos sent with listings and look one up for every wallet "
                             "without one (needs Pillow and the internet)")
    args = parser.parse_args()

    features = load_registry(args.src)
    wallets = load_wallets(args.src, features)
    if args.fetch_logos:
        update_logos(wallets, args.logos, args.src)
    add_logos(wallets, args.logos)

    data = {
        # Build metadata shown in the site footer.
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "source_repo": REPO_URL,
        "source_commit": source_commit(args.src),
        "features": features,
        "wallets": wallets,
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Wrote {args.out}: {len(wallets)} wallets, {len(features)} features")


if __name__ == "__main__":
    main()
