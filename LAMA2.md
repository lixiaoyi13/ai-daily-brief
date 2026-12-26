# 🧬 LAMA2 研究快讯

[打开独立工作流](https://github.com/lixiaoyi13/ai-daily-brief/actions/workflows/lama2.yml) · [查看执行记录](https://github.com/lixiaoyi13/ai-daily-brief/actions/workflows/lama2.yml?query=branch%3Amain)

| 操作 | 钉钉群收到的内容 |
| --- | --- |
| 北京时间每天 08:00 和 20:00 自动检查 | 有可信新进展时发快讯，其余情况静默。GitHub 调度可能延迟。 |
| 在 main 上点 Run workflow | 立即检查，发送新进展或手动回执。核查不完整时列出失败项。 |
| 手动勾选 dry_run，或 main 上的监测代码更新 | 只在 Actions 日志预览，既不推送也不写入历史。 |

## 消息样式

**🧬 LAMA2 研究快讯**

> 北京时间 · 定时监测 · 本次新增条数

**1. 【研究阶段】具体变化**

一段简短说明，写清证据、范围和局限。

**关注点**　涉及招募时列出公开条件和下一步，最终资格由研究中心确认。

来源机构 · 注册号（如有） · 原文链接 · 发布或登记更新日期

—— LAMA2 专题 · AI 日报机器人

## 运行方式

- 复用日报的 `DINGTALK_WEBHOOK`、可选的 `DINGTALK_SECRET` 和 `DEEPSEEK_API_KEY`。页脚兼容“AI 日报”关键词。不会走邮件、飞书或其他日报渠道。
- 核对 ClinicalTrials.gov 和欧盟 CTIS，检索 Europe PMC 收录的 PubMed 文献，读取 Modalis、日本公司披露、巴塞尔大学、Anthropic、Cure CMD 和 LAMA2.com。FDA 项目页不可用时改查 openFDA 适应证。中、英、日文新闻检索仅接受白名单机构的来源链接。索引可能延迟或漏收，未直连所有国家的注册库。
- 首次从 2026-12-22 起筛选公开内容，已有试验先记录基线，随后对比状态、年龄、入排标准、研究中心与结果发布。通常回看 30 天，来源中断后回溯。模型只分析公开候选并核对原文摘录，链接取自采集结果。仅供了解研究动态，重要结论以原始资料为准。
- 工作流用独立的 `lama2-state` 分支保存公开登记快照和去重信息。未确认投递的条目保留重试机会。不要手动清空记录，以免重复推送。请勿在这个公开仓库或群消息中写入任何患者资料。
- 如果没有收到预期回执，先打开 Actions 对应的运行记录，查看是否勾选了预览、哪些来源失败、机器人是否确认发送、历史是否保存成功。核心来源、模型或推送失败会使工作流标红。若钉钉已投递但 Git 写入失败，下次检查可能重复。
- 本地离线检查可运行 `python3 -m unittest -q`。联网预览可运行 `python3 lama2_watch.py --manual --dry-run`，有候选时会调用 DeepSeek。
