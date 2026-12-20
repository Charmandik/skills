#!/usr/bin/env python3
import argparse
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_GITLAB_URL = "https://gitlab.com"
ENV_FILES = (".zshrc", ".bashrc", ".profile")
TOKEN_HELP = """GITLAB_TOKEN not found in environment or shell rc files.

How to get a token:
1. Open GitLab -> User Settings -> Access Tokens:
   https://gitlab.com/-/user_settings/personal_access_tokens
   (self-hosted: https://<your-gitlab-host>/-/user_settings/personal_access_tokens)
2. Create a personal access token.
3. Scopes: "api" to create merge requests and comments; "read_api" is enough for read-only.
4. Copy the token and add `export GITLAB_TOKEN=...` to ~/.zshrc, ~/.bashrc or ~/.profile, or set it in the environment.
5. Self-hosted GitLab: also set `export GITLAB_URL=https://<your-gitlab-host>`.
Never share or commit the token."""

MR_URL_RE = re.compile(r"^(https?://[^/]+)/(.+?)/-/merge_requests/(\d+)")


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


def resolve_project(value):
    value = value.strip()
    if re.match(r"^https?://", value):
        parsed = urllib.parse.urlparse(value)
        host = f"{parsed.scheme}://{parsed.netloc}"
        path = parsed.path.split("/-/", 1)[0].strip("/")
        if not path:
            fail("Could not find project path in GitLab URL")
        return host, path
    host = (env_value("GITLAB_URL") or DEFAULT_GITLAB_URL).rstrip("/")
    path = value.strip("/")
    if not path:
        fail("Project path is empty")
    return host, path


def resolve_mr(value, iid):
    match = MR_URL_RE.match(value.strip())
    if match:
        return match.group(1), match.group(2).strip("/"), int(match.group(3))
    if iid is None:
        fail("MR iid is required (or pass a full merge request URL)")
    try:
        iid = int(str(iid))
    except ValueError:
        fail("MR iid must be a number")
    host, project = resolve_project(value)
    return host, project, iid


def api(host, token, method, path, params=None, payload=None):
    url = f"{host.rstrip('/')}/api/v4{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = None
    headers = {"PRIVATE-TOKEN": token, "User-Agent": "gitlab-mr-skill"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
            return json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        body = exc.read(2048).decode("utf-8", errors="replace")
        if exc.code == 401:
            fail(TOKEN_HELP)
        if exc.code == 403:
            fail(f"GitLab API HTTP 403: insufficient token scope (need 'api'; 'read_api' is read-only): {body[:300]}")
        fail(f"GitLab API HTTP {exc.code}: {body[:500]}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        fail(f"GitLab request failed: {exc}")


def api_list(host, token, path, params=None):
    params = dict(params or {})
    params.setdefault("per_page", 100)
    items = []
    page = 1
    # ponytail: capped at 500 items, raise or add pagination flags if a project needs more
    while len(items) < 500:
        params["page"] = page
        batch = api(host, token, "GET", path, params=params) or []
        items.extend(batch)
        if len(batch) < params["per_page"]:
            break
        page += 1
    return items[:500]


def api_text(host, token, path, tail=200):
    url = f"{host.rstrip('/')}/api/v4{path}"
    request = urllib.request.Request(
        url, headers={"PRIVATE-TOKEN": token, "User-Agent": "gitlab-mr-skill"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read(2048).decode("utf-8", errors="replace")
        if exc.code == 401:
            fail(TOKEN_HELP)
        if exc.code == 403:
            fail(f"GitLab API HTTP 403: insufficient token scope or access: {body[:300]}")
        fail(f"GitLab API HTTP {exc.code}: {body[:500]}")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        fail(f"GitLab request failed: {exc}")
    lines = text.splitlines()
    if tail and len(lines) > tail:
        lines = lines[-tail:]
    return "\n".join(lines)


def author_name(obj):
    return (obj or {}).get("author", {}).get("username") or (obj or {}).get("username") or "unknown"


def cmd_list(host, token, project, state):
    path = f"/projects/{urllib.parse.quote(project, safe='')}/merge_requests"
    mrs = api_list(host, token, path, {"state": state})
    if not mrs:
        print("No merge requests.")
        return
    for mr in mrs:
        print(
            f"!{mr.get('iid')}\t{mr.get('state')}\t"
            f"{mr.get('source_branch')} -> {mr.get('target_branch')}\t"
            f"{author_name(mr)}\t{mr.get('title')}\t{mr.get('web_url')}"
        )


def cmd_show(host, token, project, iid):
    path = f"/projects/{urllib.parse.quote(project, safe='')}/merge_requests/{iid}"
    mr = api(host, token, "GET", path)
    reviewers = ", ".join(r.get("username", "?") for r in (mr.get("reviewers") or [])) or "-"
    labels = ", ".join(mr.get("labels") or []) or "-"
    print(f"!{mr.get('iid')} {mr.get('title')}")
    print(f"State: {mr.get('state')}")
    print(f"Draft: {'yes' if mr.get('draft') or mr.get('work_in_progress') else 'no'}")
    print(f"Author: {author_name(mr)}")
    print(f"Branches: {mr.get('source_branch')} -> {mr.get('target_branch')}")
    print(f"Merge status: {mr.get('detailed_merge_status') or mr.get('merge_status') or '-'}")
    print(f"Reviewers: {reviewers}")
    print(f"Labels: {labels}")
    print(f"URL: {mr.get('web_url')}")
    print(f"Created: {mr.get('created_at')}")
    print(f"Updated: {mr.get('updated_at')}")
    print("Description:")
    print(mr.get("description") or "-")


def cmd_comments(host, token, project, iid):
    path = f"/projects/{urllib.parse.quote(project, safe='')}/merge_requests/{iid}/discussions"
    discussions = api_list(host, token, path)
    printed = False
    for discussion in discussions:
        thread_notes = [n for n in (discussion.get("notes") or []) if not n.get("system")]
        if not thread_notes:
            continue
        printed = True
        print(f"Discussion {discussion.get('id')}")
        for note in thread_notes:
            position = note.get("position") or {}
            location = ""
            if position:
                line = position.get("new_line") or position.get("old_line")
                location = f" [{position.get('new_path') or position.get('old_path')}" + (f":{line}" if line else "") + "]"
            flags = []
            if note.get("resolvable"):
                flags.append("resolved" if note.get("resolved") else "unresolved")
            flag_text = f" ({', '.join(flags)})" if flags else ""
            print(f"- {author_name(note)} {note.get('created_at')}{location}{flag_text}")
            print(f"  {(note.get('body') or '').strip()}")
    if not printed:
        print("No comments.")


def cmd_comment(host, token, project, iid, message):
    path = f"/projects/{urllib.parse.quote(project, safe='')}/merge_requests/{iid}/notes"
    note = api(host, token, "POST", path, payload={"body": message})
    print(f"Commented on !{iid}: note {note.get('id')}")


def cmd_create(host, token, project, args):
    title = args.title
    if args.draft and not re.match(r"^(draft:|wip:)", title, re.I):
        title = f"Draft: {title}"
    payload = {
        "source_branch": args.source,
        "target_branch": args.target,
        "title": title,
        "description": args.description or "",
    }
    path = f"/projects/{urllib.parse.quote(project, safe='')}/merge_requests"
    mr = api(host, token, "POST", path, payload=payload)
    print(f"Created !{mr.get('iid')}: {mr.get('title')}")
    print(mr.get("web_url"))


def cmd_pipelines(host, token, project, iid):
    path = f"/projects/{urllib.parse.quote(project, safe='')}/merge_requests/{iid}/pipelines"
    pipelines = api_list(host, token, path)
    if not pipelines:
        print("No pipelines.")
        return
    for pipeline in pipelines:
        print(
            f"#{pipeline.get('id')}\t{pipeline.get('status')}\t{pipeline.get('ref')}\t"
            f"{(pipeline.get('sha') or '')[:8]}\t{pipeline.get('web_url')}"
        )


def cmd_jobs(host, token, project, pipeline_id):
    path = f"/projects/{urllib.parse.quote(project, safe='')}/pipelines/{pipeline_id}/jobs"
    jobs = api_list(host, token, path)
    if not jobs:
        print("No jobs.")
        return
    for job in jobs:
        print(
            f"{job.get('id')}\t{job.get('status')}\t{job.get('stage')}\t"
            f"{job.get('name')}\t{job.get('web_url')}"
        )


def cmd_log(host, token, project, job_id, tail):
    path = f"/projects/{urllib.parse.quote(project, safe='')}/jobs/{job_id}/trace"
    print(api_text(host, token, path, tail=tail))


def cmd_approvals(host, token, project, iid):
    path = f"/projects/{urllib.parse.quote(project, safe='')}/merge_requests/{iid}/approvals"
    data = api(host, token, "GET", path) or {}
    approved_by = ", ".join(
        ((item.get("user") or {}).get("username") or "?") for item in (data.get("approved_by") or [])
    ) or "-"
    print(f"Approved: {'yes' if data.get('approved') else 'no'}")
    print(f"Approvals required: {data.get('approvals_required', '-')}")
    print(f"Approvals left: {data.get('approvals_left', '-')}")
    print(f"Approved by: {approved_by}")


def cmd_merge(host, token, project, iid, sha, remove_source):
    payload = {}
    if sha:
        payload["sha"] = sha
    if remove_source:
        payload["should_remove_source_branch"] = True
    path = f"/projects/{urllib.parse.quote(project, safe='')}/merge_requests/{iid}/merge"
    mr = api(host, token, "PUT", path, payload=payload)
    print(f"Merged !{mr.get('iid')}: {mr.get('state')}")
    print(mr.get("web_url"))


def main():
    parser = argparse.ArgumentParser(description="GitLab merge request CLI via REST API v4")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list merge requests")
    p_list.add_argument("project")
    p_list.add_argument("--state", default="opened", choices=["opened", "merged", "closed", "all"])

    p_show = sub.add_parser("show", help="show merge request details")
    p_show.add_argument("project_or_url")
    p_show.add_argument("iid", nargs="?")

    p_comments = sub.add_parser("comments", help="list merge request comments")
    p_comments.add_argument("project_or_url")
    p_comments.add_argument("iid", nargs="?")

    p_comment = sub.add_parser("comment", help="add a comment to a merge request")
    p_comment.add_argument("project_or_url")
    p_comment.add_argument("iid", nargs="?")
    p_comment.add_argument("message", nargs="?")

    p_create = sub.add_parser("create", help="create a merge request")
    p_create.add_argument("project")
    p_create.add_argument("--source", required=True)
    p_create.add_argument("--target", required=True)
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--description", default="")
    p_create.add_argument("--draft", action="store_true")

    p_pipelines = sub.add_parser("pipelines", help="list merge request pipelines")
    p_pipelines.add_argument("project_or_url")
    p_pipelines.add_argument("iid", nargs="?")

    p_jobs = sub.add_parser("jobs", help="list jobs of a pipeline")
    p_jobs.add_argument("project")
    p_jobs.add_argument("pipeline_id")

    p_log = sub.add_parser("log", help="print tail of a job log")
    p_log.add_argument("project")
    p_log.add_argument("job_id")
    p_log.add_argument("--tail", type=int, default=200)

    p_approvals = sub.add_parser("approvals", help="show merge request approvals")
    p_approvals.add_argument("project_or_url")
    p_approvals.add_argument("iid", nargs="?")

    p_merge = sub.add_parser("merge", help="merge a merge request")
    p_merge.add_argument("project_or_url")
    p_merge.add_argument("iid", nargs="?")
    p_merge.add_argument("--sha")
    p_merge.add_argument("--remove-source-branch", action="store_true")

    args = parser.parse_args()
    token = env_value("GITLAB_TOKEN")
    if not token:
        fail(TOKEN_HELP)

    if args.command == "list":
        host, project = resolve_project(args.project)
        cmd_list(host, token, project, args.state)
    elif args.command == "show":
        host, project, iid = resolve_mr(args.project_or_url, args.iid)
        cmd_show(host, token, project, iid)
    elif args.command == "comments":
        host, project, iid = resolve_mr(args.project_or_url, args.iid)
        cmd_comments(host, token, project, iid)
    elif args.command == "comment":
        if "/-/merge_requests/" in args.project_or_url:
            if args.message is not None:
                fail("Usage: comment <mr-url> <message>")
            message = args.iid
            if not message:
                fail("Comment message is required")
            host, project, iid = resolve_mr(args.project_or_url, None)
        else:
            if args.iid is None or args.message is None:
                fail("Usage: comment <project> <iid> <message>")
            host, project, iid = resolve_mr(args.project_or_url, args.iid)
            message = args.message
        cmd_comment(host, token, project, iid, message)
    elif args.command == "create":
        host, project = resolve_project(args.project)
        cmd_create(host, token, project, args)
    elif args.command == "pipelines":
        host, project, iid = resolve_mr(args.project_or_url, args.iid)
        cmd_pipelines(host, token, project, iid)
    elif args.command == "jobs":
        host, project = resolve_project(args.project)
        cmd_jobs(host, token, project, args.pipeline_id)
    elif args.command == "log":
        host, project = resolve_project(args.project)
        cmd_log(host, token, project, args.job_id, args.tail)
    elif args.command == "approvals":
        host, project, iid = resolve_mr(args.project_or_url, args.iid)
        cmd_approvals(host, token, project, iid)
    elif args.command == "merge":
        host, project, iid = resolve_mr(args.project_or_url, args.iid)
        cmd_merge(host, token, project, iid, args.sha, args.remove_source_branch)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
