#!/usr/bin/env python3
"""Audit official source URLs across product reference docs."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_PRODUCTS_DIR = Path("skills/agent-skills-setup/references/products")
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; skills-repo-doc-link-checker/0.14.0; "
    "+https://github.com/Luckycat133/skills-repo)"
)
URL_RE = re.compile(r"https://[^\s<>()\[\]`'\"\x00-\x1f]+")
DOUBLE_SCHEME_RE = re.compile(r"https://.*https://", re.IGNORECASE)
NESTED_MD_LINK_RE = re.compile(r"\[[^\]]*\[[^\]]*\][^\]]*\]\([^)]*\)")
PLACEHOLDER_HOSTS = (
    "example.com",
    "mycompany.com",
    "localhost",
    "127.0.0.1",
)
BOT_SHIELD_STATUSES = {403, 429, 567}


@dataclass(frozen=True)
class LinkFinding:
    file: str
    line: int
    url: str
    category: str
    status: int | None = None
    reason: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "file": self.file,
            "line": self.line,
            "url": self.url,
            "category": self.category,
            "status": self.status,
            "reason": self.reason,
        }


def _trim_url(raw: str) -> str:
    cleaned = raw.rstrip(",.;:!?'")
    while cleaned.endswith(")") and cleaned.count("(") < cleaned.count(")"):
        cleaned = cleaned[:-1]
    return cleaned


def classify_syntax(url: str, line_text: str) -> tuple[str, str]:
    if DOUBLE_SCHEME_RE.search(url):
        return "malformed", "doubled_https_scheme"
    if NESTED_MD_LINK_RE.search(line_text) and url in line_text:
        return "malformed", "nested_markdown_link"
    parsed = urlparse(url)
    host = (parsed.hostname or "").strip(".")
    if parsed.scheme != "https" or not host or "." not in host:
        return "malformed", "invalid_hostname"
    if any(ch.isspace() for ch in url):
        return "malformed", "whitespace_in_url"
    return "syntax_ok", ""


def iter_product_docs(products_dir: Path) -> list[Path]:
    if not products_dir.exists():
        return []
    return sorted(p for p in products_dir.rglob("*.md") if p.is_file())


def _is_placeholder_host(url: str) -> bool:
    host = (urlparse(url).hostname or "").strip(".").lower()
    if not host:
        return False
    for ph in PLACEHOLDER_HOSTS:
        if host == ph or host.endswith("." + ph):
            return True
    return False


def extract_links(repo_root: Path, products_dir: Path) -> tuple[list[LinkFinding], int]:
    docs = iter_product_docs(products_dir)
    findings: list[LinkFinding] = []
    for doc in docs:
        rel = doc.relative_to(repo_root).as_posix() if doc.is_relative_to(repo_root) else doc.as_posix()
        text = doc.read_text(encoding="utf-8", errors="replace")
        in_fence = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for match in URL_RE.finditer(line):
                url = _trim_url(match.group(0))
                if _is_placeholder_host(url):
                    continue
                cat, reason = classify_syntax(url, line)
                findings.append(LinkFinding(file=rel, line=lineno, url=url, category=cat, reason=reason))
    return findings, len(docs)


def _http_request(url: str, method: str, timeout: float) -> tuple[int | None, str]:
    req = urllib.request.Request(
        url,
        method=method,
        headers={
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = getattr(resp, "status", None) or resp.getcode()
            return int(code), "ok"
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.reason or f"http_{exc.code}"
    except urllib.error.URLError as exc:
        return None, str(exc.reason or exc)
    except Exception as exc:  # pragma: no cover
        return None, str(exc)


def probe_live_url(url: str, timeout: float = 10.0) -> tuple[str, int | None, str]:
    status, reason = _http_request(url, "HEAD", timeout)
    if status in (400, 403, 404, 405, 429, 501) or status is None:
        get_status, get_reason = _http_request(url, "GET", timeout)
        if get_status is not None:
            status, reason = get_status, get_reason
        elif status is None:
            reason = get_reason
    if status is None:
        return "network_error", None, reason
    if 200 <= status < 400:
        return "ok", status, reason
    if status in BOT_SHIELD_STATUSES:
        return "blocked_bot_shield", status, reason
    if status in (404, 410) or status >= 500:
        return "broken", status, reason
    return "other_http", status, reason


def check_links(
    repo_root: Path,
    products_dir: Path,
    live: bool = False,
    workers: int = 16,
    timeout: float = 10.0,
) -> dict[str, object]:
    findings, doc_count = extract_links(repo_root, products_dir)
    results: list[LinkFinding] = []
    unique_live_urls: list[str] = []
    seen_live: set[str] = set()

    for item in findings:
        if item.category == "malformed":
            results.append(item)
        elif not live:
            results.append(LinkFinding(item.file, item.line, item.url, "unchecked", None, "offline_mode"))
        else:
            if item.url not in seen_live:
                seen_live.add(item.url)
                unique_live_urls.append(item.url)

    if live:
        live_map: dict[str, tuple[str, int | None, str]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            future_map = {pool.submit(probe_live_url, u, timeout): u for u in unique_live_urls}
            for fut in concurrent.futures.as_completed(future_map):
                url = future_map[fut]
                live_map[url] = fut.result()
        for item in findings:
            if item.category == "malformed":
                continue
            cat, code, reason = live_map[item.url]
            results.append(LinkFinding(item.file, item.line, item.url, cat, code, reason))

    results.sort(key=lambda r: (r.category, r.file, r.line, r.url))
    counts: dict[str, int] = {}
    for r in results:
        counts[r.category] = counts.get(r.category, 0) + 1

    malformed_count = counts.get("malformed", 0)
    broken_count = counts.get("broken", 0)
    blocked_count = counts.get("blocked_bot_shield", 0)
    ok_count = counts.get("ok", 0)
    unchecked_count = counts.get("unchecked", 0)

    return {
        "mode": "live" if live else "offline",
        "docs_scanned": doc_count,
        "total_links": len(results),
        "unique_live_urls": len(unique_live_urls),
        "counts": {
            "malformed": malformed_count,
            "broken": broken_count,
            "blocked_bot_shield": blocked_count,
            "ok": ok_count,
            "unchecked": unchecked_count,
            "network_error": counts.get("network_error", 0),
            "other_http": counts.get("other_http", 0),
        },
        "findings": [r.to_dict() for r in results if r.category != "ok" and r.category != "unchecked"],
    }


def render_markdown_summary(report: dict[str, object]) -> str:
    counts = report["counts"]  # type: ignore[index]
    findings = report["findings"]  # type: ignore[index]
    lines = [
        "## Doc Link Freshness Report",
        "",
        f"- Mode: `{report['mode']}`",
        f"- Docs scanned: **{report['docs_scanned']}**",
        f"- Total links: **{report['total_links']}**",
        f"- Malformed URLs: **{counts['malformed']}**",
        f"- Broken (404/410/5xx): **{counts['broken']}**",
        f"- Blocked (`blocked_bot_shield` 403/429): **{counts['blocked_bot_shield']}**",
        f"- OK (2xx/3xx): **{counts['ok']}**",
        f"- Unchecked (offline): **{counts['unchecked']}**",
        f"- Network errors: **{counts['network_error']}**",
        f"- Other HTTP: **{counts['other_http']}**",
        "",
    ]
    notable = [f for f in findings if f["category"] in ("malformed", "broken", "blocked_bot_shield", "network_error")]
    if notable:
        lines.extend([
            "| Category | Status | File:Line | URL | Reason |",
            "| --- | --- | --- | --- | --- |",
        ])
        for item in notable[:100]:
            status = "" if item["status"] is None else str(item["status"])
            url = str(item["url"]).replace("|", "%7C")
            reason = str(item["reason"]).replace("|", "/")
            lines.append(
                f"| `{item['category']}` | {status} | `{item['file']}:{item['line']}` | {url} | {reason} |"
            )
    else:
        lines.append("No malformed, broken, or bot-shielded links detected.")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check product reference doc links.")
    parser.add_argument("--products-dir", default=str(DEFAULT_PRODUCTS_DIR))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="Offline syntax/structural audit only.")
    mode.add_argument("--live", action="store_true", help="Live parallel HTTP HEAD/GET check.")
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")
    parser.add_argument("--markdown-summary", default="", help="Write Markdown summary to path.")
    parser.add_argument(
        "--fail-on-broken",
        action="store_true",
        help="Exit 1 on malformed URLs or confirmed 404/410/5xx broken links.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = Path(__file__).resolve().parent.parent
    products_dir = Path(args.products_dir)
    if not products_dir.is_absolute():
        products_dir = repo_root / products_dir

    report = check_links(
        repo_root=repo_root,
        products_dir=products_dir,
        live=bool(args.live and not args.offline),
        workers=args.workers,
        timeout=args.timeout,
    )

    if args.markdown_summary:
        summary_path = Path(args.markdown_summary)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        with summary_path.open("a", encoding="utf-8") as fh:
            fh.write(render_markdown_summary(report))

    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        sys.stdout.write(render_markdown_summary(report))

    counts = report["counts"]  # type: ignore[index]
    if args.fail_on_broken and (int(counts["malformed"]) > 0 or int(counts["broken"]) > 0):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
