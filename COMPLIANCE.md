# 合规说明

本文件逐条列出被索引仓库的许可证状态与可执行边界。核对日期：2026-12-13。

## 一、结论先行

| 处置方式 | 合法 | 说明 |
|---|---|---|
| 记录仓库名、作者、Star、体积等元数据 | ✅ | 事实性信息，不受著作权保护 |
| 超链接跳转到原仓库 | ✅ | 不涉及复制 |
| 摘要式一句话简介（自己写的） | ✅ | 属评论/介绍，非复制 |
| **复制正文 Markdown 到新仓库** | ⚠️ | 仅限下列 14 个许可证允许的仓库，且须履行署名义务 |
| **镜像整个仓库（含图片、PDF）** | ❌ | 未声明许可证者一律不可 |
| **打包 PDF / 电子书再分发** | ❌ | 书籍类内容另有出版方权利，开源许可通常不覆盖 |
| 去除作者信息后重新发布 | ❌ | 侵犯署名权，即使许可证允许转载也禁止 |

## 二、逐仓库明细

排序按本地体量。`可转载` 列表示该许可证是否允许对外再分发内容（仍需履行署名等义务）。

| # | 仓库 | 作者 | 许可证 | 可转载 | 说明 |
|---|---|---|---|---|---|
| 1 | CodeGuide | fuzhengwei | Apache-2.0 | ✅ | 保留 LICENSE 与 NOTICE |
| 2 | JavaGuideBooster | JGPY | 未声明 | ❌ | 含 PDF 讲义，风险叠加 |
| 3 | lemon-guide | yu120 | MIT | ✅ | 保留版权声明 |
| 4 | toBeBetterJavaer | itwanger | 未声明 | ❌ | 作者明确保留版权 |
| 5 | BingheGuide | saiyueze | Apache-2.0 | ✅ | 托管于 Gitee |
| 6 | java-design-patterns | mifengjun | CC0-1.0 | ✅ | 公共领域，无义务 |
| 7 | waterdrop | dunwu | CC-BY-SA-4.0 | ✅ | 须署名 + 同协议共享 |
| 8 | note | fyuanfen | 未声明 | ❌ | — |
| 9 | OnJava8-PDF | Knn120 | 未声明 | ❌ | 原书版权归 Bruce Eckel |
| 10 | CS-Notes | CyC2018 | 未声明 | ❌ | 星标最高，转载风险最大 |
| 11 | CS-Notes-PDF | GavinHwa | 未声明 | ❌ | 对 #10 的二次搬运 |
| 12 | spring-boot-tutorial | turnon | CC-BY-SA-4.0 | ✅ | 托管于 Gitee |
| 13 | JavaInterview | HappySnailSunshine | Apache-2.0 | ✅ | 保留 NOTICE |
| 14 | bigsai-algorithm | javasmall | 未声明 | ❌ | — |
| 15 | JavaGuide | Snailclimb | Apache-2.0 | ✅ | 保留 NOTICE |
| 16 | OnJava8 | go_dream | MIT | ⚠️ | 仓库声明 MIT，但原著版权归 Bruce Eckel，属译文授权瑕疵 |
| 17 | blog | turnon | CC-BY-SA-4.0 | ✅ | 托管于 Gitee |
| 18 | JVMByteCodeGitBook | wujiuye | 未声明 | ❌ | 属电子书性质 |
| 19 | Java-Interview-Advanced | shishan100 | Apache-2.0 | ✅ | 保留 NOTICE |
| 20 | spring-tutorial | turnon | CC-BY-SA-4.0 | ✅ | 托管于 Gitee |
| 21 | db-tutorial | turnon | CC-BY-SA-4.0 | ✅ | 托管于 Gitee |
| 22 | JavaGuide-Interview | Snailclimb | 未声明 | ❌ | 与 #15 同作者，但此仓库无 LICENSE |
| 23 | raft-zh_cn | gspandy | 未声明 | ❌ | 原论文版权归 USENIX 与作者 |
| 24 | butte-java-note | cicadasmile | Apache-2.0 | ✅ | 托管于 Gitee |
| 25 | oneone1995-blog | oneone1995 | 未声明 | ❌ | — |
| 26 | JavaFamily | AobingJava | 未声明 | ❌ | — |
| 27 | Destiny-Notes | wx-chevalier | 未声明 | ❌ | 本地副本仅 2 次提交，内容不全 |
| 28 | Books-Free-Books | lTbgykio | 未声明 | ❌ | **GitHub 原仓库已 404** |

统计：可转载 14（含 1 个 ⚠️），不可转载 14。

## 三、三条红线

1. **不要把 `lesson-solution` 整个目录推成一个公开仓库。** 28 个仓库的 `.git` 合计 4.7 GB，工作区 2.4 GB；一旦公开，等于一次性再分发 4710 篇他人文档、7337 张图片、69 个 PDF。
2. **不要用「学习资料合集」的名义规避。** 是否侵权看行为（复制 + 向公众提供），与用途命名无关。
3. **不要依赖「作者没告我」。** `Books-Free-Books` 的 404 就是路径终点；GitHub 的 DMCA 流程一次投诉即可让整个账号的仓库下架。

## 四、如果确实需要正文

| 目标 | 合规做法 |
|---|---|
| 站内全文检索 | 只索引自己写的摘要与元数据；正文用 iframe / 链接跳转（注意原站 `X-Frame-Options`） |
| 离线阅读 | 保留在本地私有目录，不公开、不提供下载 |
| 二次整理 | 从 14 个可转载仓库中取材，逐篇标注来源、作者、许可证，衍生作品按 CC-BY-SA 同协议发布 |
| 使用不可转载的内容 | 逐一联系作者取得书面授权，并在仓库内保存授权记录 |
