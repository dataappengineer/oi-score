"""Smoke tests — verify the package imports and the ingest stub is wired."""

from __future__ import annotations


def test_package_imports() -> None:
    import oi_score

    assert oi_score.__version__


def test_ingest_helpers() -> None:
    from oi_score.ingest import _candidate_urls, _normalize, _split_into_blocks

    assert _normalize("https://example.com/about/") == "https://example.com/about"
    assert _normalize("https://example.com/") == "https://example.com/"

    candidates = _candidate_urls("https://example.com")
    assert "https://example.com/" in candidates
    assert any(u.endswith("/pricing") for u in candidates)

    blocks = _split_into_blocks(
        "First paragraph that is long enough to keep.\n\n"
        "tiny\n\n"
        "Second paragraph that is also long enough to keep around."
    )
    assert len(blocks) == 2
