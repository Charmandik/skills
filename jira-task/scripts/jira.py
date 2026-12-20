#!/usr/bin/env python3
import argparse
import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ENV_FILES = (".zshrc", ".bashrc", ".profile")
ISSUE_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*-\d+$")
TOKEN_HELP = """JIRA_API_TOKEN not found in environment or shell rc files.

How to get a token (Jira Cloud):
1. Open https://id.atlassian.com/manage-profile/security/api-tokens
2. Create an API token and copy it.
3. Add to ~/.zshrc, ~/.bashrc or ~/.profile (or environment):
   export JIRA_URL=https://<your-site>.atlassian.net
   export JIRA_EMAIL=<your-email>
   export JIRA_API_TOKEN=<api-token>

How to get a token (Jira Server / Data Center):
1. Open your Jira profile menu -> Personal Access Tokens (Jira 9+; may be under Profile / Account settings).
2. Create a personal access token and copy it.
3. Add to your shell rc file or environment:
   export JIRA_URL=https://<your-jira-host>[/context]
   export JIRA_API_TOKEN=<personal-access-token>
   (JIRA_EMAIL is optional and only switches auth to Basic.)

Never share or commit the token."""


def fail(message):
    raise SystemExit(message)


def env_value(name):
    value = os.environ.get(name, "").strip()
    if value:
        return value
    for fname in ENV_FILES:
        rc = Path.home() / fname
        if not rc.exists():
            continue
        for line in rc.read_text(encoding="utf-8", errors="ignore").splitlines():
            match = re.match(rf"^\s*(?:export\s+)?{name}=(.+?)\s*$", line)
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


def resolve_issue(value):
    value = value.strip()
    if re.match(r"^https?://", value):
        parsed = urllib.parse.urlparse(value)
        path = parsed.path
        if "/browse/" not in path:
            fail("Could not find /browse/<KEY> in Jira URL")
        prefix, key = path.split("/browse/", 1)
        key = key.split("/", 1)[0].strip()
        if not ISSUE_KEY_RE.match(key):
            fail(f"Unexpected Jira issue key: {key}")
        base = f"{parsed.scheme}://{parsed.netloc}{prefix}".rstrip("/")
        return base, key.upper()
    if not ISSUE_KEY_RE.match(value):
        fail("Expected a Jira issue key like PROJ-123 or a full issue URL")
    base = (env_value("JIRA_URL") or "").rstrip("/")
    if not base:
        fail("JIRA_URL is not set (needed when passing an issue key instead of a URL)")
    return base, value.upper()


def is_cloud(base):
    host = (urllib.parse.urlparse(base).hostname or "").lower()
    return host.endswith(".atlassian.net")


def auth_headers(base, email, token):
    headers = {"Accept": "application/json", "User-Agent": "jira-task-skill"}
    if is_cloud(base):
        if not email:
            fail("JIRA_EMAIL is required for Jira Cloud (used with JIRA_API_TOKEN for Basic auth)")
        raw = f"{email}:{token}".encode("utf-8")
        headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")
    elif email:
        raw = f"{email}:{token}".encode("utf-8")
        headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")
    else:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def api(base, headers, method, path, params=None, payload=None):
    version = "3" if is_cloud(base) else "2"
    url = f"{base}/rest/api/{version}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = None
    req_headers = dict(headers)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
            return json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        body = exc.read(2048).decode("utf-8", errors="replace")
        if exc.code == 401:
            fail(TOKEN_HELP)
        if exc.code == 403:
            fail(f"Jira API HTTP 403: no access or insufficient permissions: {body[:300]}")
        fail(f"Jira API HTTP {exc.code}: {body[:500]}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        fail(f"Jira request failed: {exc}")


def adf_to_text(node, indent=""):
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if not isinstance(node, dict):
        return ""
    kind = node.get("type")
    content = node.get("content") or []
    attrs = node.get("attrs") or {}
    if kind == "text":
        text = node.get("text", "")
        for mark in node.get("marks") or []:
            if mark.get("type") == "link":
                href = (mark.get("attrs") or {}).get("href")
                if href and href != text:
                    text += f" ({href})"
        return text
    if kind == "hardBreak":
        return "\n"
    if kind == "doc":
        return "\n".join(adf_to_text(child, indent) for child in content)
    if kind in ("paragraph", "heading"):
        return "".join(adf_to_text(child, indent) for child in content)
    if kind == "codeBlock":
        return "```\n" + "".join(adf_to_text(child) for child in content) + "\n```"
    if kind in ("bulletList", "orderedList"):
        lines = []
        for idx, item in enumerate(content, 1):
            prefix = "- " if kind == "bulletList" else f"{idx}. "
            item_text = adf_to_text(item, indent + "  ").strip()
            lines.append(indent + prefix + item_text.replace("\n", "\n" + indent + "  "))
        return "\n".join(lines)
    if kind == "listItem":
        return "\n".join(adf_to_text(child, indent) for child in content)
    if kind in ("inlineCard", "blockCard"):
        return attrs.get("url", "")
    if kind == "mention":
        return "@" + (attrs.get("text") or attrs.get("id") or "user")
    if kind == "emoji":
        return attrs.get("text") or ""
    return "".join(adf_to_text(child, indent) for child in content)


def render_field(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and "type" in value:
        return adf_to_text(value)
    return json.dumps(value, ensure_ascii=False)


def text_to_adf(text):
    paragraphs = []
    for line in text.split("\n"):
        node = {"type": "paragraph", "content": []}
        if line:
            node["content"].append({"type": "text", "text": line})
        paragraphs.append(node)
    return {"type": "doc", "version": 1, "content": paragraphs}


def person(field):
    if not field:
        return "-"
    return field.get("displayName") or field.get("name") or field.get("emailAddress") or "-"


def cmd_show(base, headers, key):
    issue = api(base, headers, "GET", f"/issue/{urllib.parse.quote(key)}")
    fields = issue.get("fields") or {}
    issue_type = (fields.get("issuetype") or {}).get("name") or "-"
    status = (fields.get("status") or {}).get("name") or "-"
    priority = (fields.get("priority") or {}).get("name") or "-"
    labels = ", ".join(fields.get("labels") or []) or "-"
    components = ", ".join(c.get("name", "?") for c in (fields.get("components") or [])) or "-"
    print(f"{issue.get('key', key)} {fields.get('summary', '')}".rstrip())
    print(f"Type: {issue_type}")
    print(f"Status: {status}")
    print(f"Priority: {priority}")
    print(f"Assignee: {person(fields.get('assignee'))}")
    print(f"Reporter: {person(fields.get('reporter'))}")
    print(f"Labels: {labels}")
    print(f"Components: {components}")
    print(f"Created: {fields.get('created', '-')}")
    print(f"Updated: {fields.get('updated', '-')}")
    print(f"URL: {base}/browse/{issue.get('key', key)}")
    attachments = fields.get("attachment") or []
    if attachments:
        print("Attachments:")
        for item in attachments:
            print(f"- {item.get('filename')} ({item.get('size', '?')} bytes): {item.get('content', '')}")
    links = fields.get("issuelinks") or []
    if links:
        print("Links:")
        for link in links:
            link_type = (link.get("type") or {}).get("name") or "relates to"
            other = link.get("outwardIssue") or link.get("inwardIssue") or {}
            if other:
                other_fields = other.get("fields") or {}
                print(f"- {link_type} {other.get('key')}: {other_fields.get('summary', '')}")
    print("Description:")
    print(render_field(fields.get("description")) or "-")
    comments = api(base, headers, "GET", f"/issue/{urllib.parse.quote(key)}/comment", params={"maxResults": 100})
    comment_items = (comments or {}).get("comments") or []
    print(f"Comments ({len(comment_items)}):")
    if not comment_items:
        print("-")
    for comment in comment_items:
        body = render_field(comment.get("body"))
        print(f"- {person(comment.get('author'))} {comment.get('created', '')}:")
        for line in (body or "").strip().splitlines():
            print(f"  {line}")


def cmd_list(base, headers, jql, limit):
    if is_cloud(base):
        result = api(
            base,
            headers,
            "GET",
            "/search/jql",
            params={"jql": jql, "maxResults": limit, "fields": "summary,status,assignee,priority,updated"},
        )
    else:
        result = api(
            base,
            headers,
            "GET",
            "/search",
            params={"jql": jql, "maxResults": limit, "fields": "summary,status,assignee,priority,updated"},
        )
    issues = (result or {}).get("issues") or []
    if not issues:
        print("No issues.")
        return
    for issue in issues:
        fields = issue.get("fields") or {}
        status = (fields.get("status") or {}).get("name") or "-"
        priority = (fields.get("priority") or {}).get("name") or "-"
        print(
            f"{issue.get('key')}\t{status}\t{priority}\t{person(fields.get('assignee'))}\t"
            f"{fields.get('summary', '')}\t{base}/browse/{issue.get('key')}"
        )


def cmd_comment(base, headers, key, message):
    payload = {"body": text_to_adf(message) if is_cloud(base) else message}
    comment = api(base, headers, "POST", f"/issue/{urllib.parse.quote(key)}/comment", payload=payload)
    print(f"Commented on {key}: comment {comment.get('id')}")


def main():
    parser = argparse.ArgumentParser(description="Jira issue CLI via REST API")
    sub = parser.add_subparsers(dest="command", required=True)

    p_show = sub.add_parser("show", help="show issue details and comments")
    p_show.add_argument("issue")

    p_list = sub.add_parser("list", help="search issues with JQL")
    p_list.add_argument("--jql", default="assignee = currentUser() AND resolution = Unresolved ORDER BY updated DESC")
    p_list.add_argument("--limit", type=int, default=30)

    p_comment = sub.add_parser("comment", help="add a comment to an issue")
    p_comment.add_argument("issue")
    p_comment.add_argument("message")

    args = parser.parse_args()
    token = env_value("JIRA_API_TOKEN")
    if not token:
        fail(TOKEN_HELP)
    email = env_value("JIRA_EMAIL") or ""

    if args.command == "list":
        base = (env_value("JIRA_URL") or "").rstrip("/")
        if not base:
            fail("JIRA_URL is not set")
        headers = auth_headers(base, email, token)
        cmd_list(base, headers, args.jql, args.limit)
    elif args.command == "show":
        base, key = resolve_issue(args.issue)
        headers = auth_headers(base, email, token)
        cmd_show(base, headers, key)
    elif args.command == "comment":
        base, key = resolve_issue(args.issue)
        headers = auth_headers(base, email, token)
        cmd_comment(base, headers, key, args.message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
