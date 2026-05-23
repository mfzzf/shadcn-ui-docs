#!/usr/bin/env python3
"""crawl.py — fetch shadcn/ui docs into references/.

Strategy
--------
1. Fetch the upstream `llms.txt` index from `https://ui.shadcn.com/llms.txt`.
   It's a markdown file shaped like:

       # shadcn/ui
       > ...summary...
       ## Section
       - [Title](https://ui.shadcn.com/docs/...): one-line description.

2. Parse every `- [Title](URL): description` link whose URL is on `ui.shadcn.com`.
3. For each doc URL, fetch `<url>.md` (shadcn's docs site serves raw markdown when
   you append `.md`). JSON schema links (e.g. `/schema/registry.json`) are saved
   verbatim.
4. Write one file per page under `references/pages/<slug>.md` and a top-level
   `references/INDEX.md` with the source URL, sync timestamp, and a clickable list.

The skill itself just points readers at `references/`; this script is the only
thing that touches the network.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "references"
PAGES = REF / "pages"

INDEX_URL = "https://ui.shadcn.com/llms.txt"
USER_AGENT = "Mozilla/5.0 (compatible; ucloud-modelverse-skills/1.0; +https://github.com/mfzzf/SKILLS)"

LINK_RE = re.compile(r"^\s*-\s*\[([^\]]+)\]\((https?://[^)]+)\)\s*:?\s*(.*?)\s*$")
SECTION_RE = re.compile(r"^(##+)\s+(.*?)\s*$")


def fetch(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def slugify(s: str, max_len: int = 90) -> str:
    s = s.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s[:max_len] or "untitled")


def parse_index(text: str) -> tuple[list[tuple[str, str, str, str]], str]:
    """Return ([(section, title, url, description), ...], header_blob).

    header_blob is everything before the first `## ` section — we save it as
    `references/pages/_overview.md` so the top-level shadcn/ui blurb is included
    in the local mirror.
    """
    lines = text.splitlines()
    section = ""
    header_lines: list[str] = []
    items: list[tuple[str, str, str, str]] = []
    in_header = True
    for line in lines:
        m_sec = SECTION_RE.match(line)
        if m_sec:
            in_header = False
            section = m_sec.group(2).strip()
            continue
        if in_header:
            header_lines.append(line)
            continue
        m_link = LINK_RE.match(line)
        if not m_link:
            continue
        title, url, desc = m_link.group(1).strip(), m_link.group(2).strip(), m_link.group(3).strip()
        if "ui.shadcn.com" not in url:
            continue
        items.append((section, title, url, desc))
    return items, "\n".join(header_lines).strip()


def doc_md_url(url: str) -> str:
    """Translate a doc page URL into its raw-markdown sibling.

    `https://ui.shadcn.com/docs/components/button` → `.../button.md`.
    JSON schemas and already-suffixed URLs are returned untouched.
    """
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.rstrip("/")
    if path.endswith((".json", ".md", ".mdx", ".txt")):
        return url
    return urllib.parse.urlunparse(parsed._replace(path=path + ".md"))


def url_to_slug(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.strip("/")
    path = re.sub(r"^docs/?", "", path)
    if not path:
        path = "docs-index"
    # Schemas live at /schema/<name>.json — keep that prefix discoverable.
    if parsed.path.startswith("/schema/"):
        path = "schema-" + Path(parsed.path).stem
    return slugify(path.replace("/", "-"))


def fetch_one(url: str) -> tuple[str, bytes | None, str | None]:
    """Return (md_url, body, error). One of body/error is None."""
    md_url = doc_md_url(url)
    try:
        body = fetch(md_url)
    except urllib.error.HTTPError as e:
        # Fallback to the .mdx form if upstream still uses that.
        if md_url.endswith(".md"):
            try:
                body = fetch(md_url[:-3] + ".mdx")
                return md_url, body, None
            except Exception as e2:
                return md_url, None, f"{e} / {e2}"
        return md_url, None, str(e)
    except urllib.error.URLError as e:
        return md_url, None, f"network: {e.reason}"
    return md_url, body, None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index-url", default=INDEX_URL)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    log = (lambda *_: None) if args.quiet else (lambda *a: print(*a, file=sys.stderr))

    log(f"→ fetching index {args.index_url}")
    try:
        idx_body = fetch(args.index_url)
    except urllib.error.URLError as e:
        sys.exit(f"network error fetching index: {e.reason}")

    idx_text = idx_body.decode("utf-8")
    items, header_blob = parse_index(idx_text)
    log(f"  · index parsed: {len(items)} doc links")

    # Reset pages dir so removed-upstream files actually disappear.
    if PAGES.exists():
        for old in PAGES.glob("*"):
            if old.is_file():
                old.unlink()
    PAGES.mkdir(parents=True, exist_ok=True)

    # Save the index verbatim and the leading overview blob.
    (REF / "llms.txt").write_bytes(idx_body)
    if header_blob:
        (PAGES / "_overview.md").write_text(header_blob + "\n", encoding="utf-8")

    saved: list[tuple[str, str, str, str, str, int]] = []  # (section, title, slug, url, md_url, bytes)
    failed: list[tuple[str, str, str]] = []                # (url, md_url, error)

    seen_slugs: dict[str, int] = {}
    def claim_slug(base: str) -> str:
        n = seen_slugs.get(base, 0)
        seen_slugs[base] = n + 1
        return base if n == 0 else f"{base}-{n+1}"

    fetch_targets = [(section, title, url, desc) for section, title, url, desc in items]

    with cf.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(fetch_one, url): (section, title, url, desc)
                   for section, title, url, desc in fetch_targets}
        for fut in cf.as_completed(futures):
            section, title, url, desc = futures[fut]
            md_url, body, err = fut.result()
            if err or body is None:
                log(f"  ✗ {url}  → {err}")
                failed.append((url, md_url, err or "unknown"))
                continue
            slug = claim_slug(url_to_slug(url))
            target = PAGES / f"{slug}.md"
            # Prepend a small frontmatter-ish header so each file is self-describing.
            text = body.decode("utf-8", errors="replace")
            header = (
                f"<!--\n"
                f"title: {title}\n"
                f"section: {section}\n"
                f"source: {url}\n"
                f"raw: {md_url}\n"
                f"description: {desc}\n"
                f"-->\n\n"
            )
            target.write_text(header + text, encoding="utf-8")
            saved.append((section, title, slug, url, md_url, len(body)))

    saved.sort(key=lambda r: (r[0], r[1].lower()))
    fetched_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    lines = [
        "# shadcn/ui Docs — Reference Mirror",
        "",
        f"_Source index:_ <{args.index_url}>",
        "",
        f"_Last synced:_ {fetched_at}  ·  _pages:_ {len(saved)}  ·  _failed:_ {len(failed)}",
        "",
        "Pages are fetched as raw markdown from `<url>.md` and written under `pages/`. ",
        "Each file has a tiny HTML comment header with `title`/`section`/`source`/`raw`/`description`.",
        "",
    ]
    last_section = None
    for section, title, slug, url, md_url, n in saved:
        if section != last_section:
            lines.append("")
            lines.append(f"## {section or 'Other'}")
            lines.append("")
            last_section = section
        lines.append(
            f"- [`pages/{slug}.md`](./pages/{slug}.md) — {title}  ({n:,} B)  "
            f"([source]({url}))"
        )

    if failed:
        lines.append("")
        lines.append("## Failed")
        lines.append("")
        for url, md_url, err in failed:
            lines.append(f"- {url}  (tried `{md_url}`) — {err}")

    (REF / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"✓ wrote {len(saved)} pages under {PAGES} ({len(failed)} failed)")
    return 0 if not failed else 0  # don't fail the script on a few 404s


if __name__ == "__main__":
    sys.exit(main())
