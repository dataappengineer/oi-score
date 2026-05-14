"""Stage 1 — Ingest.

Fetch a curated set of pages from a target site and extract clean text blocks
using trafilatura. Output: ``corpus.jsonl`` under the run directory, one
record per text block.

This is a runnable stub. It will not crawl the whole site — only a curated set
of paths that almost always carry operational signal, plus anything listed in
``sitemap.xml`` up to a small cap.

Usage:
    python -m oi_score.ingest https://example.com --out runs/example
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura

# Curated entry points where operational signal tends to live.
CURATED_PATHS: tuple[str, ...] = (
    "/",
    "/about",
    "/about-us",
    "/company",
    "/services",
    "/solutions",
    "/products",
    "/pricing",
    "/plans",
    "/faq",
    "/help",
    "/support",
    "/docs",
    "/documentation",
    "/careers",
    "/jobs",
    "/team",
    "/contact",
    "/terms",
    "/policies",
    "/refund-policy",
    "/privacy",
    "/blog",
)

DEFAULT_MAX_PAGES = 30
DEFAULT_TIMEOUT = 15.0
USER_AGENT = "oi-score/0.0.1 (+https://github.com/dataappengineer/oi-score)"


def _normalize(url: str) -> str:
    """Strip fragments and trailing slashes (except for the root)."""
    parsed = urlparse(url)
    path = parsed.path.rstrip("/") or "/"
    return f"{parsed.scheme}://{parsed.netloc}{path}"


def _candidate_urls(base: str) -> list[str]:
    base = base.rstrip("/")
    return [_normalize(urljoin(base + "/", p.lstrip("/"))) for p in CURATED_PATHS]


def _sitemap_urls(base: str, client: httpx.Client, limit: int = 50) -> list[str]:
    """Best-effort sitemap fetch. Returns same-domain URLs only."""
    domain = urlparse(base).netloc
    sitemap_url = urljoin(base.rstrip("/") + "/", "sitemap.xml")
    try:
        resp = client.get(sitemap_url, timeout=DEFAULT_TIMEOUT)
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
    except (httpx.HTTPError, ET.ParseError):
        return []

    urls: list[str] = []
    # XML namespace handling — sitemaps use a default namespace.
    for loc in root.iter():
        if loc.tag.endswith("loc") and loc.text:
            u = loc.text.strip()
            if urlparse(u).netloc == domain:
                urls.append(_normalize(u))
            if len(urls) >= limit:
                break
    return urls


def _block_id(source: str, idx: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", urlparse(source).path.lower()).strip("-") or "root"
    return f"{slug}-{idx:04d}"


def _split_into_blocks(text: str) -> list[str]:
    """Naively split on blank lines. Keeps blocks compact and citable."""
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return [p for p in parts if len(p) >= 40]  # drop trivially-short fragments


def fetch_corpus(target: str, max_pages: int = DEFAULT_MAX_PAGES) -> list[dict]:
    """Fetch and extract clean text blocks from a target site.

    Returns a list of records: ``{source, block_id, text}``.
    """
    base = target.rstrip("/")
    headers = {"User-Agent": USER_AGENT}

    with httpx.Client(headers=headers, follow_redirects=True, timeout=DEFAULT_TIMEOUT) as client:
        candidates = list(dict.fromkeys(_candidate_urls(base) + _sitemap_urls(base, client)))
        candidates = candidates[:max_pages]

        records: list[dict] = []
        for url in candidates:
            try:
                resp = client.get(url)
            except httpx.HTTPError as e:
                print(f"  · skip {url} ({e.__class__.__name__})", file=sys.stderr)
                continue
            if resp.status_code != 200 or not resp.text:
                continue

            extracted = trafilatura.extract(
                resp.text,
                include_comments=False,
                include_tables=True,
                favor_recall=True,
            )
            if not extracted:
                continue

            blocks = _split_into_blocks(extracted)
            for idx, block in enumerate(blocks):
                records.append(
                    {
                        "source": url,
                        "block_id": _block_id(url, idx),
                        "text": block,
                    }
                )
            print(f"  · {url} → {len(blocks)} blocks", file=sys.stderr)

    return records


def write_corpus(records: list[dict], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "corpus.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oi_score.ingest", description="OI Score — Stage 1 ingest")
    parser.add_argument("url", help="Target site URL (e.g. https://example.com)")
    parser.add_argument("--out", default="runs/latest", help="Output directory (default: runs/latest)")
    parser.add_argument(
        "--max-pages",
        type=int,
        default=DEFAULT_MAX_PAGES,
        help=f"Maximum pages to fetch (default: {DEFAULT_MAX_PAGES})",
    )
    args = parser.parse_args(argv)

    print(f"Ingesting {args.url} (max {args.max_pages} pages)…", file=sys.stderr)
    records = fetch_corpus(args.url, max_pages=args.max_pages)
    out_path = write_corpus(records, Path(args.out))

    print(
        f"\nWrote {len(records)} blocks from {len({r['source'] for r in records})} pages → {out_path}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
