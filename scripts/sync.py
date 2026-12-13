#!/usr/bin/env python3
"""刷新 lesson-solution 索引的元数据。

用法:
    python scripts/sync.py --local "D:/Workspaces/GitSolutions/lesson-solution"
    python scripts/sync.py --local ... --no-api      # 只扫本地，不联网
    GITHUB_TOKEN=xxx python scripts/sync.py --local ...   # 提高 API 限额

行为:
  * 重算每个仓库的 docs / images / sizeMB（排除 .git）
  * 从 git remote 读取原仓库地址与托管平台
  * 用 GitHub 公开 API 刷新 star 与许可证（可关闭）
  * 保留手工维护的 desc / topics / level / caution 字段，绝不覆盖
  * 同步写出 data/catalog.json 与 data/catalog.js
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

DOC_EXT = {".md", ".markdown"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}

LICENSE_HINTS = [
    ("MIT", re.compile(r"MIT License")),
    ("Apache-2.0", re.compile(r"Apache License")),
    ("CC0-1.0", re.compile(r"CC0 1\.0")),
    ("CC-BY-SA-4.0", re.compile(r"Attribution-ShareAlike 4\.0")),
    ("CC-BY-SA-4.0", re.compile(r"Creative Commons Attribution-ShareAlike")),
    ("CC-BY-NC-SA-4.0", re.compile(r"Attribution-NonCommercial-ShareAlike")),
    ("CC-BY-NC-4.0", re.compile(r"Attribution-NonCommercial")),
    ("GPL-3.0", re.compile(r"GNU GENERAL PUBLIC LICENSE\s+Version 3")),
    ("GPL-2.0", re.compile(r"GNU GENERAL PUBLIC LICENSE\s+Version 2")),
    ("MPL-2.0", re.compile(r"Mozilla Public License")),
]

REDISTRIBUTABLE = {"Apache-2.0", "MIT", "CC0-1.0", "CC-BY-SA-4.0"}


def git_remote(path: Path):
    try:
        out = subprocess.run(
            ["git", "-C", str(path), "config", "--get", "remote.origin.url"],
            capture_output=True, text=True, timeout=15,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def detect_license(path: Path):
    for f in sorted(path.iterdir()):
        if f.is_file() and re.match(r"^(LICEN[SC]E|COPYING)", f.name, re.I):
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")[:4000]
            except Exception:
                continue
            for spdx, pat in LICENSE_HINTS:
                if pat.search(text):
                    return spdx
            return "NOASSERTION"
    return "NOASSERTION"


def scan(path: Path):
    docs = images = 0
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            fp = Path(root) / name
            try:
                total += fp.stat().st_size
            except OSError:
                continue
            ext = fp.suffix.lower()
            if ext in DOC_EXT:
                docs += 1
            elif ext in IMG_EXT:
                images += 1
    return docs, images, round(total / 1024 / 1024, 1)


def gh_meta(owner, repo, token=None):
    url = f"https://api.github.com/repos/{owner}/{repo}"
    req = urllib.request.Request(url, headers={
        "User-Agent": "lesson-solution-kb-sync",
        "Accept": "application/vnd.github+json",
    })
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode("utf-8"))
        lic = (d.get("license") or {}).get("spdx_id") or "NOASSERTION"
        return d.get("stargazers_count"), lic
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:
        print(f"    ! API 失败 {owner}/{repo}: {e}", file=sys.stderr)
        return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", required=True, help="lesson-solution 目录")
    ap.add_argument("--data", default=None, help="catalog.json 路径，默认 <repo>/data/catalog.json")
    ap.add_argument("--no-api", action="store_true", help="不联网刷新 star")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent.parent
    data_path = Path(args.data) if args.data else here / "data" / "catalog.json"
    local = Path(args.local)

    if not data_path.exists():
        sys.exit(f"找不到 {data_path}")
    db = json.loads(data_path.read_text(encoding="utf-8"))
    token = os.environ.get("GITHUB_TOKEN")

    by_name = {}
    updated = 0

    for item in db["items"]:
        d = local / item["name"]
        if not d.is_dir():
            print(f"  - 跳过 {item['name']}（本地不存在）")
            continue

        docs, images, size = scan(d)
        item["docs"], item["images"], item["sizeMB"] = docs, images, size

        remote = git_remote(d)
        if remote:
            m = re.search(r"(github\.com|gitee\.com)[:/]([^/]+)/(.+?)(?:\.git)?$", remote)
            if m:
                host, owner, repo = m.group(1).split(".")[0], m.group(2), m.group(3)
                item["host"] = host
                item["home"] = remote.replace(".git", "")
                by_name[item["name"]] = (host, owner, repo)

        lic = detect_license(d)
        if lic != "NOASSERTION":
            item["license"] = lic
        item["redistributable"] = item["license"] in REDISTRIBUTABLE

        updated += 1
        print(f"  ✓ {item['name']:<26} {docs:>4} 篇 {images:>5} 图 {size:>7.1f} MB  {item['license']}")

    if not args.no_api:
        print("\n刷新 GitHub 元数据…")
        for name, (host, owner, repo) in by_name.items():
            if host != "github":
                continue
            stars, lic = gh_meta(owner, repo, token)
            item = next(i for i in db["items"] if i["name"] == name)
            if stars is not None:
                item["stars"] = stars
                print(f"  ★ {name:<26} {stars}")
            if lic and lic != "NOASSERTION":
                item["license"] = lic
                item["redistributable"] = lic in REDISTRIBUTABLE

    db["generatedAt"] = __import__("datetime").date.today().isoformat()

    data_path.write_text(
        json.dumps(db, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    js_path = data_path.parent / "catalog.js"
    js_path.write_text(
        "window.LESSON_CATALOG = " + json.dumps(db, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    print(f"\n完成：{updated} 个仓库已更新 → {data_path}")
    print(f"      {js_path}")


if __name__ == "__main__":
    main()
