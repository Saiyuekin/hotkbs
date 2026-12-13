# KBS · 开源知识库

个人技术知识库站点，两个板块。**默认首页是 AI 每日观察**。

| 页面 | 内容 | 数据来源 |
|---|---|---|
| `index.html` | **AI 项目每日观察**（默认首页），8 个方向，每 2 小时自动刷新 | GitHub Actions 定时抓取 |
| `repos.html` | 28 个 Java 学习与面试开源仓库的**合规索引** | 本地 `lesson-solution` 目录 + GitHub API |
| `ai.html` | 兼容旧链接的跳转页，指向 `index.html` | — |

整个站点的原则只有一条：**只记录元数据与链接，不托管任何第三方正文。**

仓库：`https://github.com/Saiyuekin/hotkbs`
线上地址：`https://saiyuekin.github.io/hotkbs/`

---

## 一、为什么索引页只能做「索引」

`D:\Workspaces\GitSolutions\lesson-solution` 下 28 个目录全部来自他人仓库的 `git clone`，不是本人作品。逐个核查许可证后得到：

| 许可证 | 数量 | 能否公开转载 |
|---|---|---|
| Apache-2.0 | 6 | 可以，须保留版权与 NOTICE |
| CC-BY-SA-4.0 | 5 | 可以，须署名并以相同协议共享 |
| MIT | 2 | 可以，须保留版权声明 |
| CC0-1.0 | 1 | 无条件 |
| **未声明许可证** | **14** | **不可以** |

未声明许可证不等于公共领域。依《伯尔尼公约》，无许可证的内容默认「保留所有权利」。而这 14 个里包含 star 最高的 CS-Notes（18.7 万）、toBeBetterJavaer（1.8 万）——恰恰是最想聚合的那批。

更直接的证据：`Books-Free-Books` 在本地只剩一个 README，GitHub 原地址已返回 **404**，是书籍 PDF 聚合仓库因版权投诉下架的样本。

所以边界很清晰：**元数据与超链接是事实，可自由汇编；正文是他人表达，只能给链接。** 详见 [COMPLIANCE.md](COMPLIANCE.md)。

## 二、AI 每日观察是怎么跑起来的

入口：`.github/workflows/daily-ai.yml`

```
每 2 小时整点（UTC 00:00 / 02:00 / 04:00 …，北京时间 08:00 / 10:00 / 12:00 …）
  → python scripts/fetch_ai.py
      · 按「8 个分类 × 若干 topic」矩阵调 GitHub Search API
      · 筛选条件：star ≥ 800 且近 60 天有推送（排除停更仓库）
      · 与上一轮快照比对，算 star 增量、标记 NEW
      · 写 data/ai-daily.json 与 data/ai-daily.js
      · 归档到 data/ai-history/YYYY-MM-DD.json，同一天保留最后一轮，共留 14 天
  → git commit + push
  → pages.yml 监听到 push，自动重新发布
```

8 个分类按优先级归属，一个项目只进一类：

`Agent 与工作流` → `模型与推理` → `RAG 与向量检索` → `多模态生成` → `编程助手` → `MCP 与工具协议` → `训练与微调` → `应用与产品`

首次运行没有上一轮快照，会把 `baseline` 置为 `true` 并跳过新增/增量统计，避免虚报。

## 三、部署

```bash
cd kbs
git remote add origin git@github.com:Saiyuekin/hotkbs.git
git -c core.sshCommand="ssh -i ~/.ssh/kbs_deploy_key" push -u origin main
```

然后到仓库 **Settings → Pages → Source** 选 **GitHub Actions**。之后每次 push（含定时抓取）都会自动重新发布，无需人工干预。

## 四、目录结构

```
kbs/
├── index.html                  # AI 每日观察（默认首页）
├── repos.html                  # 开源索引页
├── ai.html                     # 旧链接跳转页
├── data/
│   ├── catalog.json / .js      # 28 个仓库的元数据
│   ├── ai-daily.json / .js     # 最新一轮 AI 榜单
│   └── ai-history/             # 近 14 天历史快照
├── scripts/
│   ├── sync.py                 # 重算本地仓库体量 + 刷新 star
│   └── fetch_ai.py             # 抓取 AI 项目（每 2 小时调用）
├── .github/workflows/
│   ├── pages.yml               # push 即发布
│   └── daily-ai.yml            # 每 2 小时抓取
├── COMPLIANCE.md               # 逐仓库许可证明细
├── LINKS.md                    # 原仓库链接清单
└── LICENSE                     # MIT，仅覆盖本站代码
```

## 五、本地运行

```bash
python -m http.server 8767        # 然后打开 http://127.0.0.1:8767
```

页面同时提供了 `data/*.js` 封装，直接双击 `index.html`（`file://`）也能正常显示数据，代价是不走 HTTP 缓存。

## 六、许可

本站代码与数据整理以 **MIT** 发布，**不覆盖**任何被索引仓库的内容。AI 榜单中的项目同样只展示公开元数据，正文权利归各自作者。
