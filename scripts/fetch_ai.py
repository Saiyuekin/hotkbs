#!/usr/bin/env python3
"""每 2 小时抓取 GitHub 上的 AI 相关项目，生成 data/ai-daily.json。

由 .github/workflows/daily-ai.yml 每 2 小时定时调用，也可本地手动跑：
    GITHUB_TOKEN=xxx python scripts/fetch_ai.py
    python scripts/fetch_ai.py --offline-check    # 只校验输出结构，不联网

设计要点：
  * 用 GitHub Search API 按「主题 × 关键词」矩阵取候选，而不是单一 trending（无官方接口）
  * 与上一轮快照比对，算出 star 增量与「本轮新增」
  * 保留最近 14 天归档，供页面画趋势
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DAILY = DATA / "ai-daily.json"
HISTORY = DATA / "ai-history"

# 分类 → 检索词。顺序即优先级：一个仓库命中多个分类时归属第一个。
CATEGORIES: list[tuple[str, list[str]]] = [
    ("Agent 与工作流", ["llm-agent", "ai-agent", "autonomous-agents", "workflow-automation"]),
    ("模型与推理", ["llm", "llm-inference", "large-language-model", "ollama"]),
    ("RAG 与向量检索", ["rag", "retrieval-augmented-generation", "vector-database", "embedding"]),
    ("多模态生成", ["text-to-image", "text-to-video", "diffusion", "multimodal", "text-to-speech"]),
    ("编程助手", ["coding-assistant", "code-generation", "ai-coding", "copilot"]),
    ("MCP 与工具协议", ["mcp", "model-context-protocol", "function-calling"]),
    ("训练与微调", ["fine-tuning", "lora", "rlhf", "training"]),
    ("应用与产品", ["chatbot", "ai-assistant", "gpt", "chatgpt"]),
]

MIN_STARS = 800
PER_QUERY = 15
MAX_ITEMS = 90
KEEP_HISTORY_DAYS = 14


def api(url: str, token: str | None):
    req = urllib.request.Request(url, headers={
        "User-Agent": "ai-daily-board",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def search(q: str, token: str | None, per_page: int = PER_QUERY):
    params = urllib.parse.urlencode({
        "q": q, "sort": "stars", "order": "desc", "per_page": per_page,
    })
    return api(f"https://api.github.com/search/repositories?{params}", token)


def build_queries():
    """近 60 天仍有推送、star 达标的活跃项目，避免收录已停更的旧仓库。"""
    since = (date.today() - timedelta(days=60)).isoformat()
    for cat, topics in CATEGORIES:
        for t in topics:
            yield cat, f"topic:{t} stars:>{MIN_STARS} pushed:>{since}"


def load_prev():
    if DAILY.exists():
        try:
            return json.loads(DAILY.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline-check", action="store_true")
    args = ap.parse_args()

    today = date.today().isoformat()
    prev = load_prev()
    prev_items = {i["full"]: i for i in prev.get("items", [])}

    if args.offline_check:
        print(f"离线校验：上一轮快照 {len(prev_items)} 条，分类 {len(CATEGORIES)} 组，输出路径 {DAILY}")
        return

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    picked: dict[str, dict] = {}
    scanned = 0
    errors = 0

    for cat, q in build_queries():
        try:
            res = search(q, token)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            errors += 1
            print(f"  ! {q}: {e}", file=sys.stderr)
            if isinstance(e, urllib.error.HTTPError) and e.code == 403:
                time.sleep(30)  # 触发二级限流，退一步
            continue

        for it in res.get("items", []):
            scanned += 1
            full = it["full_name"]
            if full in picked:
                # 已被更靠前的分类收走：只补充主题标签
                extra = [t for t in (it.get("topics") or []) if t not in picked[full]["topics"]]
                picked[full]["topics"] = (picked[full]["topics"] + extra)[:8]
                continue
            picked[full] = {
                "full": full,
                "name": it["name"],
                "owner": it["owner"]["login"],
                "url": it["html_url"],
                "stars": it["stargazers_count"],
                "lang": it.get("language") or "",
                "desc": (it.get("description") or "").strip(),
                "topics": (it.get("topics") or [])[:8],
                "category": cat,
                "createdAt": (it.get("created_at") or "")[:10],
                "pushedAt": (it.get("pushed_at") or "")[:10],
                "license": (it.get("license") or {}).get("spdx_id") or "NOASSERTION",
            }
        time.sleep(2.2)  # Search API 认证后 30 次/分钟

    # 增量与去重标记。首次运行没有上一轮快照，此时全部算「基线」，不虚报新增。
    is_baseline = not prev_items
    for full, it in picked.items():
        old = prev_items.get(full)
        it["isNew"] = (old is None) and not is_baseline
        if old and not is_baseline:
            it["delta"] = it["stars"] - old["stars"]
        else:
            it["delta"] = 0

    items = sorted(picked.values(), key=lambda x: x["stars"], reverse=True)[:MAX_ITEMS]

    by_cat: dict[str, int] = {}
    for it in items:
        by_cat[it["category"]] = by_cat.get(it["category"], 0) + 1

    payload = {
        "date": today,
        "baseline": is_baseline,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "criteria": {
            "minStars": MIN_STARS,
            "activeWithinDays": 60,
            "categories": [c for c, _ in CATEGORIES],
        },
        "stats": {
            "scanned": scanned,
            "kept": len(items),
            "newToday": sum(1 for i in items if i["isNew"]),
            "errors": errors,
            "byCategory": by_cat,
        },
        "items": items,
    }

    DATA.mkdir(parents=True, exist_ok=True)
    HISTORY.mkdir(parents=True, exist_ok=True)
    DAILY.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 同时输出 JS 封装：让页面用 file:// 直接打开也能读到数据，无需起服务
    (DATA / "ai-daily.js").write_text(
        "window.AI_DAILY = " + json.dumps(payload, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    (HISTORY / f"{today}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 清理过期归档
    cutoff = date.today() - timedelta(days=KEEP_HISTORY_DAYS)
    for f in HISTORY.glob("*.json"):
        try:
            if date.fromisoformat(f.stem) < cutoff:
                f.unlink()
        except ValueError:
            pass

    print(f"完成：扫描 {scanned} 条命中去重后保留 {len(items)} 个，本轮新增 {payload['stats']['newToday']} 个")
    for cat, n in sorted(by_cat.items(), key=lambda x: -x[1]):
        print(f"  {cat:<18} {n}")


if __name__ == "__main__":
    main()
