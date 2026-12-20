#!/usr/bin/env python3
import re
import sys
import urllib.parse
from pathlib import Path

URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+")
TRAILING = ".,;:!?"


def clean_url(url):
    url = url.rstrip(TRAILING)
    while url.endswith(")") and url.count("(") < url.count(")"):
        url = url[:-1].rstrip(TRAILING)
    return url


def classify(url):
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    if host == "figma.com" or host.endswith(".figma.com"):
        if any(path.startswith(f"/{kind}/") for kind in ("design", "file", "board", "proto")):
            return "figma"
        return "other"
    if re.search(r"/-/merge_requests/\d+", path):
        return "gitlab_mr"
    if re.search(r"/-/issues/\d+", path):
        return "gitlab_issue"
    if re.search(r"/browse/[A-Za-z][A-Za-z0-9_]*-\d+", path):
        return "jira"
    if "gitlab" in host or "/-/" in path:
        return "gitlab"
    if host == "github.com" or host.endswith(".github.com"):
        return "github"
    return "other"


def read_input(args):
    chunks = []
    if not args:
        chunks.append(sys.stdin.read())
    else:
        for arg in args:
            if arg == "-":
                chunks.append(sys.stdin.read())
            elif arg.startswith("@"):
                chunks.append(Path(arg[1:]).expanduser().read_text(encoding="utf-8"))
            else:
                chunks.append(arg)
    return "\n".join(chunks)


def extract_links(text):
    seen = set()
    links = []
    for match in URL_RE.finditer(text):
        url = clean_url(match.group(0))
        if url in seen:
            continue
        seen.add(url)
        links.append((classify(url), url))
    return links


def main():
    text = read_input(sys.argv[1:])
    links = extract_links(text)
    if not links:
        print("No links found.")
        return 0
    for kind, url in links:
        print(f"{kind}\t{url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
