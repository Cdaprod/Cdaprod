#!/usr/bin/env python3
"""Read-only by default; apply requires an explicitly reviewed manifest digest."""
import argparse
import base64
import hashlib
import json
import os
import re
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path

OWNER = "Cdaprod"
START = "<!-- cdaprod:branding:start -->"
END = "<!-- cdaprod:branding:end -->"
ROOT = "https://raw.githubusercontent.com/Cdaprod/Cdaprod/main/assets/branding/"
HEADER = (START + '\n<p align="center">\n'
          + f'  <img src="{ROOT}logo.svg#gh-light-mode-only" alt="Cdaprod/" width="80%">\n'
          + f'  <img src="{ROOT}logo-dark.svg#gh-dark-mode-only" alt="Cdaprod/" width="80%">\n'
          + '</p>\n' + END)
BASE = "https://api.github.com"

def api(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)

def eligible(r):
    return (r["owner"]["login"].lower() == OWNER.lower()
            and r["fork"] is False and r["archived"] is False
            and r["mirror_url"] is None)

def discover():
    rows = []
    page = 1
    while True:
        data = api(f"/installation/repositories?per_page=100&page={page}")
        batch = data["repositories"]
        rows.extend(batch)
        if len(batch) < 100:
            if len(rows) != data["total_count"] or len({r["id"] for r in rows}) != len(rows):
                raise RuntimeError("Inventory changed or incomplete; retry")
            return sorted(rows, key=lambda r: (r["pushed_at"] or "", r["id"]), reverse=True)
        page += 1

def reconcile(raw):
    # Never rewrite existing bytes, including line endings and unrelated images.
    text = raw.decode("utf-8")
    if START in text or END in text:
        return "already-branded" if text.count(START) == text.count(END) == 1 and ROOT in text else "review-markers", raw
    if "Cdaprod/Cdaprod/" in text and "assets/branding/" in text:
        return "review-existing-branding", raw
    if text.startswith(("\ufeff", "---\n", "---\r\n")):
        return "review-frontmatter", raw
    return "prepend", HEADER.encode() + b"\n\n" + raw

def inspect(r):
    name = r["full_name"]
    branch = r["default_branch"]
    entry = {"repo": name, "id": r["id"], "branch": branch, "pushed_at": r["pushed_at"]}
    if not eligible(r):
        return dict(entry, status="excluded")
    try:
        f = api(f"/repos/{name}/readme?ref=" + urllib.parse.quote(branch, safe=""))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return dict(entry, status="missing-or-inaccessible-readme")
        raise
    if f.get("type") != "file" or f.get("encoding") != "base64":
        return dict(entry, status="review-unsupported-readme")
    raw = base64.b64decode(f["content"])
    try:
        status, new = reconcile(raw)
    except UnicodeDecodeError:
        return dict(entry, status="review-encoding")
    # Metadata cannot establish authorship of detached upstream copies.
    # Every proposed write therefore requires explicit per-repository provenance approval.
    return dict(entry, status=status, path=f["path"], sha=f["sha"],
                proposed_sha256=hashlib.sha256(new).hexdigest(),
                provenance="manual-review-required" if status == "prepend" else "not-applicable")

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def apply(manifest, approved):
    entries = {e["repo"]: e for e in manifest["entries"]}
    if not approved or len(set(approved)) != len(approved):
        raise ValueError("Provide unique explicitly approved repository names")
    for name in approved:
        e = entries[name]
        if e["status"] != "prepend":
            raise ValueError("Not a proposed write: " + name)
        r = api("/repos/" + name)
        if not eligible(r) or r["id"] != e["id"] or r["default_branch"] != e["branch"]:
            raise RuntimeError("Repository changed: " + name)
        current = inspect(r)
        for key in ("status", "path", "sha", "proposed_sha256"):
            if current[key] != e[key]:
                raise RuntimeError("Stale manifest: " + name)
    for name in approved:
        e = entries[name]
        path = "/repos/" + name + "/contents/" + urllib.parse.quote(e["path"], safe="/")
        f = api(path + "?ref=" + urllib.parse.quote(e["branch"], safe=""))
        if f["sha"] != e["sha"]:
            raise RuntimeError("README changed: " + name)
        status, new = reconcile(base64.b64decode(f["content"]))
        if status != "prepend" or digest(new) != e["proposed_sha256"]:
            raise RuntimeError("Proposed content changed: " + name)
        result = api(path, "PUT", {"message": "docs(branding): synchronize canonical wordmark",
            "content": base64.b64encode(new).decode(), "sha": e["sha"], "branch": e["branch"]})
        print(name, result["commit"]["sha"], flush=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", default="branding-manifest.json")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--digest")
    p.add_argument("--approved", nargs="*", default=[])
    args = p.parse_args()
    path = Path(args.manifest)
    if args.apply:
        raw = path.read_bytes()
        if digest(raw) != args.digest:
            p.error("Reviewed manifest digest required")
        apply(json.loads(raw), args.approved)
    else:
        rows = discover()
        entries = [inspect(r) for r in rows]
        raw = (json.dumps({"version": 1, "entries": entries}, indent=2) + "\n").encode()
        path.write_bytes(raw)
        print("Manifest SHA256:", digest(raw))
        print("Inventory:", len(rows), "eligible:", sum(eligible(r) for r in rows))
        for status in sorted({e["status"] for e in entries}):
            print(status, sum(e["status"] == status for e in entries))

if __name__ == "__main__":
    main()
