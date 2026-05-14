"""CLI entrypoint for the OI Score engine.

Currently only the ``ingest`` stage is wired. Extract / graph / judge / report
will follow.
"""

from __future__ import annotations

import sys

import click

from oi_score import __version__
from oi_score.ingest import main as ingest_main


@click.group(help="Operational Intelligence Score — engine CLI")
@click.version_option(__version__)
def cli() -> None:
    pass


@cli.command(help="Stage 1 — Fetch curated pages from a target site")
@click.argument("url")
@click.option("--out", default="runs/latest", show_default=True, help="Output directory")
@click.option("--max-pages", type=int, default=30, show_default=True, help="Max pages to fetch")
def ingest(url: str, out: str, max_pages: int) -> None:
    rc = ingest_main(["--out", out, "--max-pages", str(max_pages), url])
    sys.exit(rc)


@cli.command(help="Stage 2–5 — not yet implemented")
@click.argument("url")
def audit(url: str) -> None:  # noqa: ARG001
    click.echo("The full audit pipeline is not yet implemented in this scaffold.", err=True)
    click.echo("Run `oi-score ingest <url>` for the only working stage today.", err=True)
    sys.exit(2)


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
