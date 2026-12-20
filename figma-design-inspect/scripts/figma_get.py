#!/usr/bin/env python3
import argparse
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_ROOT = "https://api.figma.com/v1"
TOKEN_FILES = (".zshrc", ".bashrc", ".profile")
TOKEN_HELP = """FIGMA_TOKEN not found in environment or shell rc files.

How to get a token:
1. Open Figma -> Settings -> Security -> Personal access tokens (https://www.figma.com/settings).
2. Generate a new token with scope "File content: read" (file_content:read).
3. Export it: add `export FIGMA_TOKEN=...` to ~/.zshrc, ~/.bashrc or ~/.profile, or set it in the environment.
4. Re-run this script. Never share or commit the token."""


def fail(message):
    raise SystemExit(message)


def parse_figma_url(url):
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if host != "figma.com" and not host.endswith(".figma.com"):
        fail("Not a Figma URL")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2 or parts[0] not in {"design", "file", "board", "proto"}:
        fail("Unsupported Figma URL path")
    file_key = parts[1]
    if not re.fullmatch(r"[A-Za-z0-9]+", file_key):
        fail("Unexpected Figma file key")
    query = urllib.parse.parse_qs(parsed.query)
    raw_node = (query.get("node-id") or [None])[0]
    if raw_node is None:
        return file_key, None, None
    raw_node = raw_node.strip()
    if not re.fullmatch(r"[A-Za-z0-9:-]+", raw_node):
        fail("Unexpected Figma node-id")
    return file_key, raw_node.replace("-", ":"), raw_node.replace(":", "-")


def resolve_storage_dir():
    override = os.environ.get("FIGMA_NOTES_DIR")
    base = Path(override).expanduser() if override else Path.home() / "notes"
    return base / "figma"


def find_token():
    token = os.environ.get("FIGMA_TOKEN", "").strip()
    if token:
        return token
    for name in TOKEN_FILES:
        rc = Path.home() / name
        if not rc.exists():
            continue
        for line in rc.read_text(encoding="utf-8", errors="ignore").splitlines():
            match = re.match(r"^\s*(?:export\s+)?FIGMA_TOKEN=(.+?)\s*$", line)
            if not match:
                continue
            value = match.group(1).strip()
            if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
                value = value[1:-1]
            else:
                value = value.split("#", 1)[0].strip()
            if value:
                return value
    return None


def emit(status, target, file_key, api_node):
    print(f"STATUS={status}")
    print(f"JSON={target}")
    print(f"FILE_KEY={file_key}")
    print(f"NODE_ID={api_node or ''}")
    print(f"BYTES={target.stat().st_size}")


def download(endpoint, token, target, storage_dir):
    storage_dir.mkdir(parents=True, exist_ok=True)
    try:
        storage_dir.chmod(0o700)
    except OSError:
        pass
    request = urllib.request.Request(
        endpoint,
        headers={"X-Figma-Token": token, "User-Agent": "figma-design-inspect"},
    )
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=storage_dir,
            prefix=".figma-",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            with urllib.request.urlopen(request, timeout=180) as response:
                shutil.copyfileobj(response, tmp, length=1024 * 1024)
        if tmp_path.stat().st_size == 0:
            raise RuntimeError("Figma API returned an empty response")
        os.replace(tmp_path, target)
        tmp_path = None
    except urllib.error.HTTPError as exc:
        body = exc.read(2048).decode("utf-8", errors="replace")
        fail(f"Figma API HTTP {exc.code}: {body[:500]}")
    except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
        fail(f"Figma download failed: {exc}")
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Download a Figma node JSON and print its path")
    parser.add_argument("url")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()

    file_key, api_node, file_node = parse_figma_url(args.url)
    storage_dir = resolve_storage_dir()
    node_part = file_node if file_node else "file"
    target = storage_dir / f"{file_key}__{node_part}.json"

    if not args.refresh and target.is_file() and target.stat().st_size > 0:
        emit("existing", target, file_key, api_node)
        return 0

    token = find_token()
    if not token:
        fail(TOKEN_HELP)

    if api_node:
        encoded_node = urllib.parse.quote(api_node, safe=":")
        endpoint = f"{API_ROOT}/files/{file_key}/nodes?ids={encoded_node}"
    else:
        endpoint = f"{API_ROOT}/files/{file_key}"

    download(endpoint, token, target, storage_dir)
    emit("downloaded", target, file_key, api_node)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
