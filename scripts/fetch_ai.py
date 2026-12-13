#!/usr/bin/env python3
"""每 2 小时抓取 GitHub 全站 AI 相关项目，生成 data/ai-daily.json。

由 .github/workflows/daily-ai.yml 每 2 小时定时调用，也可本地手动跑：
    GITHUB_TOKEN=xxx python scripts/fetch_ai.py
    python scripts/fetch_ai.py --offline-check    # 只校验输出结构，不联网

两路数据源（互补）：
  1. GitHub Trending 全站日榜 + 主要语言日榜（真实「今日新增 star」，能捕获爆发项目）
  2. GitHub Search API 按「分类 × topic」矩阵检索（覆盖长尾与非 Trending 的稳定项目）

AI 相关性用关键词过滤 Trending 结果；两路合并去重后，Trending 的真实日增优先作为 delta。
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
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
# append-only 时间序列：每轮把 Trending 项目逐条追加，供持续跟踪（上榜次数、热度曲线）
TREND_LOG = DATA / "trend-log.jsonl"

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

# Trending 页面的 AI 相关性关键词（中英文）
AI_PATTERN = re.compile(
    r"\b(ai|llm|agent|agents|gpt|claude|copilot|rag|embedding|embeddings|mcp|"
    r"machine.?learning|deep.?learning|neural|transformer|diffusion|ollama|"
    r"langchain|vector|inference|fine.?tun\w*|model|models|prompt|chatbot|"
    r"generative|multimodal|openai|anthropic|gemini|bot|bots|skill|skills)\b|"
    r"大模型|智能体|人工智能|生成式|多模态|机器学习|深度学习|向量|推理",
    re.I,
)

# Trending 抓取入口：全站 + 主要语言（AI 项目高度集中在这几种语言）
TRENDING_PAGES = [
    ("全站", "https://github.com/trending?since=daily"),
    ("Python", "https://github.com/trending/python?since=daily"),
    ("TypeScript", "https://github.com/trending/typescript?since=daily"),
    ("JavaScript", "https://github.com/trending/javascript?since=daily"),
    ("Go", "https://github.com/trending/go?since=daily"),
    ("Rust", "https://github.com/trending/rust?since=daily"),
]

MIN_STARS = 800
PER_QUERY = 15
MAX_ITEMS = 120
KEEP_HISTORY_DAYS = 14


# --------------------------------------------------------------------------
# 通用 HTTP
# --------------------------------------------------------------------------
def get(url: str, token: str | None, timeout: int = 25):
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; KBS-AI-Board/1.0)",
        "Accept": "text/html,application/json",
    }
    if token and "api.github.com" in url:
        headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Authorization": f"Bearer {token}",
        })
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def api(url: str, token: str | None):
    return json.loads(get(url, token))


def search(q: str, token: str | None, per_page: int = PER_QUERY):
    params = urllib.parse.urlencode({"q": q, "sort": "stars", "order": "desc", "per_page": per_page})
    return api(f"https://api.github.com/search/repositories?{params}", token)


def build_queries():
    since = (date.today() - timedelta(days=60)).isoformat()
    for _cat, topics in CATEGORIES:
        for t in topics:
            yield f"topic:{t} stars:>{MIN_STARS} pushed:>{since}"


def guess_category(text: str) -> str:
    """给 Trending 项目归类；命中顺序与 CATEGORIES 一致。"""
    t = text.lower()
    rules = [
        ("MCP 与工具协议", ("mcp", "model context protocol", "function calling")),
        ("RAG 与向量检索", ("rag", "retrieval", "vector", "embedding")),
        ("多模态生成", ("image", "video", "diffusion", "speech", "tts", "multimodal", "voice")),
        ("编程助手", ("coding", "code generation", "copilot", "developer tool", "ide", "cli")),
        ("训练与微调", ("train", "fine-tun", "lora", "rlhf", "dataset")),
        ("模型与推理", ("llm", "inference", "ollama", "model", "transformer", "gpt")),
        ("Agent 与工作流", ("agent", "autonomous", "workflow", "assistant", "bot", "skill")),
    ]
    for cat, kws in rules:
        if any(k in t for k in kws):
            return cat
    return "应用与产品"


# --------------------------------------------------------------------------
# 数据源 1：GitHub Trending（全站真实热度）
# --------------------------------------------------------------------------
def parse_trending(page_html: str, scope: str):
    """用正则解析 Box-row 卡片，零第三方依赖。GitHub Trending 该结构长期稳定。"""
    out = []
    for rank, art in enumerate(re.findall(r'<article class="Box-row">(.*?)</article>', page_html, re.S), 1):
        m_repo = re.search(r'<h2[^>]*>.*?href="/([^"/]+/[^"/]+)"', art, re.S)
        if not m_repo:
            continue
        full = m_repo.group(1)
        m_desc = re.search(r'<p[^>]*class="[^"]*col-9[^"]*"[^>]*>(.*?)</p>', art, re.S)
        desc = html.unescape(re.sub(r"<[^>]+>", "", m_desc.group(1))).strip() if m_desc else ""

        # 全站 star 总数：stargazers 链接后的数字
        m_stars = re.search(r'href="/[^"]+/stargazers"[^>]*>(.*?)</a>', art, re.S)
        stars = 0
        if m_stars:
            digits = re.sub(r"<[^>]+>", "", m_stars.group(1))
            mm = re.search(r"([\d,]+)", digits)
            if mm:
                stars = int(mm.group(1).replace(",", ""))

        # 今日新增：GitHub 官方给出的真实日增
        m_today = re.search(r"([\d,]+)\s+stars today", art)
        today_stars = int(m_today.group(1).replace(",", "")) if m_today else 0

        m_lang = re.search(r'itemprop="programmingLanguage">([^<]+)', art)
        lang = html.unescape(m_lang.group(1)).strip() if m_lang else ""

        topics = [html.unescape(t) for t in re.findall(r'href="/topics/([^"/]+)"', art)]
        out.append({
            "full": full,
            "desc": desc,
            "stars": stars,
            "todayStars": today_stars,
            "lang": lang,
            "topics": topics[:8],
            "scope": scope,
            "trendRank": rank,
        })
    return out


def fetch_trending(token: str | None):
    """抓全站 + 主要语言 Trending，按 AI 关键词过滤。"""
    seen: dict[str, dict] = {}
    scanned = 0
    errors = 0
    for scope, url in TRENDING_PAGES:
        try:
            page = get(url, token)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:
            errors += 1
            print(f"  ! Trending {scope}: {e}", file=sys.stderr)
            continue
        rows = parse_trending(page, scope)
        scanned += len(rows)
        for r in rows:
            hay = f"{r['full']} {r['desc']} {' '.join(r['topics'])}"
            if not AI_PATTERN.search(hay):
                continue
            full = r["full"]
            if full not in seen:
                seen[full] = r
            else:
                # 同一项目出现在多个榜单：保留更大的日增，合并 topics
                old = seen[full]
                if r["todayStars"] > old["todayStars"]:
                    old["todayStars"] = r["todayStars"]
                    old["scope"] = r["scope"]
                for t in r["topics"]:
                    if t not in old["topics"]:
                        old["topics"].append(t)
        time.sleep(1)
    return seen, scanned, errors


# --------------------------------------------------------------------------
# 数据源 2：Search API（长尾覆盖）
# --------------------------------------------------------------------------
def fetch_search(token: str | None):
    picked: dict[str, dict] = {}
    scanned = 0
    errors = 0
    for cat, q in zip([c for c, _ in CATEGORIES], build_queries()):
        try:
            res = search(q, token)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            errors += 1
            print(f"  ! Search {q}: {e}", file=sys.stderr)
            if isinstance(e, urllib.error.HTTPError) and e.code == 403:
                time.sleep(30)
            continue
        for it in res.get("items", []):
            scanned += 1
            full = it["full_name"]
            if full in picked:
                extra = [t for t in (it.get("topics") or []) if t not in picked[full]["topics"]]
                picked[full]["topics"] = (picked[full]["topics"] + extra)[:8]
                continue
            picked[full] = {
                "full": full,
                "desc": (it.get("description") or "").strip(),
                "stars": it["stargazers_count"],
                "todayStars": 0,
                "lang": it.get("language") or "",
                "topics": (it.get("topics") or [])[:8],
                "category": cat,
                "createdAt": (it.get("created_at") or "")[:10],
                "pushedAt": (it.get("pushed_at") or "")[:10],
                "license": (it.get("license") or {}).get("spdx_id") or "NOASSERTION",
            }
        time.sleep(2.2)  # Search API 认证后 30 次/分钟
    return picked, scanned, errors


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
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
        print(f"离线校验：上一轮快照 {len(prev_items)} 条，Trending 入口 {len(TRENDING_PAGES)} 个，"
              f"分类 {len(CATEGORIES)} 组，输出路径 {DAILY}")
        return

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    is_baseline = not prev_items

    print("抓取 GitHub Trending（全站 + 主要语言）…")
    trending, trend_scanned, trend_errors = fetch_trending(token)
    print(f"  → 扫描 {trend_scanned} 个 Trending 条目，AI 相关 {len(trending)} 个")

    print("抓取 GitHub Search（AI topic 长尾）…")
    searched, search_scanned, search_errors = fetch_search(token)
    print(f"  → 扫描 {search_scanned} 条命中，去重后 {len(searched)} 个")

    # 合并：Trending 优先（真实日增），Search 补充
    picked: dict[str, dict] = {}
    for full, it in searched.items():
        picked[full] = dict(it, source="search")
    for full, tr in trending.items():
        if full in picked:
            it = picked[full]
            it["source"] = "both"
            it["todayStars"] = tr["todayStars"]
            it["trendScope"] = tr["scope"]
            it["trendRank"] = tr["trendRank"]
            for t in tr["topics"]:
                if t not in it["topics"]:
                    it["topics"].append(t)
        else:
            picked[full] = {
                "full": full,
                "name": full.split("/")[1],
                "owner": full.split("/")[0],
                "url": f"https://github.com/{full}",
                "desc": tr["desc"],
                "stars": tr["stars"],
                "lang": tr["lang"],
                "topics": tr["topics"][:8],
                "category": guess_category(f"{tr['desc']} {' '.join(tr['topics'])}"),
                "createdAt": "",
                "pushedAt": "",
                "license": "NOASSERTION",
                "source": "trending",
                "todayStars": tr["todayStars"],
                "trendScope": tr["scope"],
                "trendRank": tr["trendRank"],
            }

    # 补全 Search 来源条目的展示字段
    for full, it in picked.items():
        it.setdefault("name", full.split("/")[1])
        it.setdefault("owner", full.split("/")[0])
        it.setdefault("url", f"https://github.com/{full}")
        it.setdefault("todayStars", 0)
        old = prev_items.get(full)
        it["isNew"] = (old is None) and not is_baseline
        # Trending 的真实日增优先；否则用两轮快照差
        if it.get("todayStars", 0) > 0:
            it["delta"] = it["todayStars"]
        elif old and not is_baseline:
            it["delta"] = it["stars"] - old["stars"]
        else:
            it["delta"] = 0

    # 排序：真实热度优先，其次 star 总量
    items = sorted(
        picked.values(),
        key=lambda x: (x.get("todayStars", 0), x["stars"]),
        reverse=True,
    )[:MAX_ITEMS]

    by_cat: dict[str, int] = {}
    by_source: dict[str, int] = {}
    for it in items:
        by_cat[it["category"]] = by_cat.get(it["category"], 0) + 1
        by_source[it["source"]] = by_source.get(it["source"], 0) + 1

    payload = {
        "date": today,
        "baseline": is_baseline,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "criteria": {
            "sources": [
                "GitHub Trending 全站日榜 + Python/TypeScript/JavaScript/Go/Rust 日榜",
                "GitHub Search API（AI topic 矩阵）",
            ],
            "trendingFilter": "描述/仓库名/topics 命中 AI 关键词",
            "searchFilter": {"minStars": MIN_STARS, "activeWithinDays": 60},
            "categories": [c for c, _ in CATEGORIES],
        },
        "stats": {
            "trendingScanned": trend_scanned,
            "trendingAI": len(trending),
            "searchScanned": search_scanned,
            "scanned": trend_scanned + search_scanned,
            "kept": len(items),
            "newToday": sum(1 for i in items if i["isNew"]),
            "errors": trend_errors + search_errors,
            "byCategory": by_cat,
            "bySource": by_source,
        },
        "items": items,
    }

    DATA.mkdir(parents=True, exist_ok=True)
    HISTORY.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    DAILY.write_text(blob, encoding="utf-8")
    (DATA / "ai-daily.js").write_text("window.AI_DAILY = " + blob, encoding="utf-8")

    # 每轮归档用「日期_时轮」命名，避免同一天多轮互相覆盖
    slot = datetime.now(timezone.utc).strftime("%H%M")
    (HISTORY / f"{today}_{slot}.json").write_text(blob, encoding="utf-8")

    # append-only：把本轮 Trending 项目逐条追加到时间序列日志
    # 每行 = 一个项目的一次上榜记录，便于统计上榜次数、热度曲线、黑马轨迹
    stamp = payload["generatedAt"]
    with TREND_LOG.open("a", encoding="utf-8") as log:
        for it in items:
            if it.get("source") not in ("trending", "both"):
                continue
            log.write(json.dumps({
                "ts": stamp,
                "full": it["full"],
                "stars": it["stars"],
                "todayStars": it.get("todayStars", 0),
                "scope": it.get("trendScope", ""),
                "rank": it.get("trendRank", 0),
                "category": it["category"],
            }, ensure_ascii=False) + "\n")

    cutoff = date.today() - timedelta(days=KEEP_HISTORY_DAYS)
    for f in HISTORY.glob("*.json"):
        try:
            if date.fromisoformat(f.stem) < cutoff:
                f.unlink()
        except ValueError:
            pass

    print(f"\n完成：Trending {trend_scanned} 条→AI {len(trending)}，Search {search_scanned} 条，"
          f"合并保留 {len(items)} 个，本轮新增 {payload['stats']['newToday']} 个")
    for src, n in sorted(by_source.items(), key=lambda x: -x[1]):
        print(f"  来源 {src:<10} {n}")
    for cat, n in sorted(by_cat.items(), key=lambda x: -x[1]):
        print(f"  {cat:<18} {n}")


if __name__ == "__main__":
    main()
