#!/usr/bin/env python3
"""把 data/trend-log.jsonl 汇总成「持续跟踪榜」，供页面展示。

用法: python scripts/trend_stats.py

输出 data/trend-stats.json / .js：
  - 每个项目：上榜轮数、首次/最近上榜、累计日增 star、峰值日增、涉及榜单
  - 按累计热度排序，取前 40
  - 不修改 trend-log.jsonl（只读）
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LOG = DATA / "trend-log.jsonl"
OUT = DATA / "trend-stats.json"
TOP_N = 40


def main():
    if not LOG.exists():
        print(f"尚无 {LOG}，先运行 fetch_ai.py")
        return

    agg: dict[str, dict] = {}
    rounds: set[str] = set()
    with LOG.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            full = r.get("full")
            if not full:
                continue
            rounds.add(r.get("ts", ""))
            a = agg.setdefault(full, {
                "full": full,
                "name": full.split("/")[1],
                "owner": full.split("/")[0],
                "url": f"https://github.com/{full}",
                "appearances": 0,
                "totalTodayStars": 0,
                "peakTodayStars": 0,
                "firstSeen": r.get("ts", ""),
                "lastSeen": r.get("ts", ""),
                "scopes": set(),
                "category": r.get("category", ""),
                "latestStars": r.get("stars", 0),
            })
            a["appearances"] += 1
            a["totalTodayStars"] += r.get("todayStars", 0) or 0
            a["peakTodayStars"] = max(a["peakTodayStars"], r.get("todayStars", 0) or 0)
            ts = r.get("ts", "")
            if ts and ts < a["firstSeen"]:
                a["firstSeen"] = ts
            if ts > a["lastSeen"]:
                a["lastSeen"] = ts
                a["latestStars"] = r.get("stars", 0)
            if r.get("scope"):
                a["scopes"].add(r["scope"])

    for a in agg.values():
        a["scopes"] = sorted(a["scopes"])

    items = sorted(
        agg.values(),
        key=lambda x: (x["appearances"], x["totalTodayStars"]),
        reverse=True,
    )[:TOP_N]

    payload = {
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rounds": len(rounds),
        "trackedProjects": len(agg),
        "items": items,
    }
    blob = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    OUT.write_text(blob, encoding="utf-8")
    (DATA / "trend-stats.js").write_text("window.TREND_STATS = " + blob, encoding="utf-8")

    print(f"汇总完成：{len(rounds)} 轮记录，{len(agg)} 个项目，输出前 {len(items)} 名")
    for a in items[:8]:
        print(f"  {a['full']:<40} 上榜 {a['appearances']} 轮  累计 +{a['totalTodayStars']}")


if __name__ == "__main__":
    main()
