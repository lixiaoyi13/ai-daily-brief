# ai-daily-brief

每天早上 **北京时间 08:00** 自动推送一份「AI 圈重大新闻摘要」到**钉钉群 / 邮件 / 飞书 / 微信**。

- 数据源：官方一手（OpenAI、DeepMind、微软研究院）+ 一线媒体（TechCrunch、The Verge、量子位、36氪）
- 筛选：DeepSeek 按 rubric 打分，只留「重大事件」，每天 ≤5 条、同类 ≤2 条
- 形态：`[类别] 标题` + `一句话要点` + `来源（T1/T2）+ 原始链接`
- 成本：GitHub Actions 免费额度内 ¥0，DeepSeek 约 ¥0.5–1.5/月
- 依赖：零第三方 Python 包，只用标准库

> ⚠️ **重要前提：仓库必须是 Public**（或账号升级到 GitHub Pro）。
> 2026 年实测：个人免费账号下的**私有仓库**，`schedule`（cron）事件不会注册——手动 `workflow_dispatch` 正常，
> 但定时永远不触发，Actions 里也看不到 scheduled 记录。这是 GitHub 未写进文档的限制，
> 见 [community #201354](https://github.com/orgs/community/discussions/201354)。密钥存在 Actions Secrets 里，
> 不会随仓库公开。

---

## 一、部署（约 20 分钟）

### 1. 创建钉钉群机器人（想用邮件可跳过）

1. 钉钉里建一个群（可以只有自己/小号），点群设置 → **机器人** → **添加机器人** → **自定义**。
2. 安全设置勾选 **加签**，复制 `SEC` 开头的密钥；**不要选 IP 白名单**（GitHub 的出口 IP 不固定）。
   也可以选「自定义关键词」，关键词填 `AI 日报`（本程序每条消息都带这个词）。
3. 复制 Webhook，形如 `https://oapi.dingtalk.com/robot/send?access_token=xxxx`。

### 2. 配置 GitHub Secrets

仓库 → Settings → Secrets and variables → Actions → **New repository secret**：

| 名称 | 必填 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | ✅ | DeepSeek 开放平台 API Key |
| `DINGTALK_WEBHOOK` | 钉钉必填 | 上一步复制的 Webhook |
| `DINGTALK_SECRET` | 钉钉加签必填 | `SEC` 开头的加签密钥；用关键词模式则不用配 |
| `SMTP_HOST` `SMTP_PORT` `SMTP_USER` `SMTP_PASS` `MAIL_TO` | 邮件必填 | 例：`smtp.qq.com` / `465` / 邮箱账号 / 授权码 / 收件地址 |

### 3. 选渠道

仓库 → Settings → Variables → Actions → **New repository variable**：

- 名称 `CHANNEL`，值 `dingtalk`（钉钉）、`email`（邮件）、`feishu`、`serverchan`
- 不配则默认 `dingtalk`

### 4. 验证

Actions → **ai-daily-brief** → **Run workflow**（手动触发会跳过等待、立即推送）。
收到消息即说明链路通；之后每天北京时间 07:50 触发、08:00 整发送。

---

## 二、时间机制（为什么尽量不会晚/漏）

- 主班车 cron `50 23 * * *`（UTC）= 北京时间 **07:50**。提前 10 分钟，避开 GitHub 整点调度高峰。
- 脚本 `--at 08:00` 会 sleep 到 08:00 再发送，吸收几分钟排队延迟。
- 若已经过了 08:00 才启动（排队晚到），**立即发送，绝不顺延到第二天**。
- **兜底班车 cron `20 0 * * *`（UTC）= 北京时间 08:20**：GitHub 的 schedule 有被丢弃或延迟数小时的已知风险。
- ⚠️ **2026 实测：GitHub 的 schedule 会晚数小时**（11-06 晚 3h51m；11-07 晚 3h26m）。这是平台级问题（2026 年大量用户报告），
  配置改不动。硬要求准点，必须用外部调度器在 07:50 调 `workflow_dispatch`（支持 `skip_wait` 输入，默认仍等到 08:00 发送），
  GitHub 的 cron 只作为兜底。
- 去重分两层：
  - **当天**：推送成功后会写 `digest_state.json` 并自动提交回仓库，第二班车看到「今天已发」直接跳过，不会重复推。
  - **跨天**：状态里同时记下本次每条新闻的指纹（链接 + 源站标题），最近 **30 天**推过的不再重复入选。
  - **链接归一化**：指纹里的链接会去掉 `?追踪参数` 和路径里的 `/YYYY/MM/DD/` 日期段——
    源站把旧稿搬到新日期路径重发时（TechCrunch 2026-12-02 干过），仍认得出是同一篇。
  - **回顾稿直接不选**：标题含 timeline / recap / roundup / 时间线 / 回顾 / 盘点 / 大事记 的，
    或摘要自称 `as it happened` / `live updates` / `reverse-chronological` 的，采集阶段就丢弃（日志会打印丢弃条数）。
- 中国无夏令时，全年不用改。

## 三、日常维护（每月 10 分钟）

```bash
python3 ai_daily_brief.py --check-feeds        # 巡检各源是否还活着
python3 ai_daily_brief.py --dry-run --fake-llm # 本地自检：抓源+渲染，不调模型、不推送
python3 ai_daily_brief.py --no-wait            # 本地立即生成并推送（需先配环境变量）
```

- 某天条数太多/太少：调 `MIN_SCORE`（默认 4）；太杂调到 4.5，太少降到 3.5。
- 某个源长期失败：把 `FEEDS` 里对应项的 `"enabled"` 改成 `False`。
- 换渠道：只改 `CHANNEL` 变量，代码不用动。
- 想先看一眼又不打扰群：Actions → **Run workflow** 时勾 **`dry_run`**，只把将要发送的内容打印到日志，不推送、不写状态、不消耗当天额度。

## 四、常见失败

| 现象 | 原因 | 处理 |
|---|---|---|
| 钉钉返回 `310000` | 关键词没命中 / 加签没配 | 检查 `DINGTALK_SECRET`，或消息里带关键词 |
| 钉钉返回 `130101` | 机器人被移出群 / Webhook 失效 | 重新添加机器人、更新 Secret |
| 邮件登录失败 | 用了登录密码而非 SMTP 授权码 | 去邮箱设置生成授权码 |
| 一条都没收到 | `DEEPSEEK_API_KEY` 没配或余额不足 | Actions 日志会打印具体错误 |
| 08:00 没收到但 Actions 有记录 | 发送渠道被拦截 | 看运行日志里的报错原文 |
| 定时完全不触发（只有手动记录） | 私有仓库 + 免费账号，schedule 不注册 | 仓库改 Public，或升级 GitHub Pro；改完推送一次触发重新注册 |
| 同一事件连推几天 / 旧闻反复出现 | 源站时间格式变化导致「无发布时间」被当成新鲜，且跨天没记住已发 | 2026-11-23 已修；再看 `--dry-run` 日志里的「丢弃无发布时间 N 条」「跨天去重：过滤掉 N 条」两行定位 |
| 旧稿被源站换日期重新发版、当成新新闻推了 | 链接路径日期变了 + 标题改了，指纹对不上；且超出记忆窗口 | 2026-12-02 已修（链接去日期段 + 窗口 30 天 + 回顾稿不选）；日志看「丢弃回顾/时间线稿 N 条」 |

## 五、文件说明

| 文件 | 作用 |
|---|---|
| `ai_daily_brief.py` | 主程序：抓取 → 去重（当天 + 跨天 30 天 + 回顾稿过滤） → 打分 → 限额（类别 2 / 单源 2） → 渲染 → 推送 |
| `.github/workflows/daily.yml` | 定时配置（UTC 23:50 触发）+ 手动输入 `skip_wait` / `dry_run` |
| `digest_state.json` | 今日已发标记 + 最近 7 天已发条目指纹（跨天去重），由 Actions 自动提交 |

---

## 六、外部触发（NAS，推荐，解决 GitHub cron 晚点）

GitHub 的 `schedule` 实测会晚 3–5 小时，准点必须靠外部调度器在 07:50 调 `workflow_dispatch`。

在群晖 NAS「控制面板 → 任务计划 → 用户定义的脚本」里建一个每天 07:50 的任务，运行：

```bash
/usr/bin/curl -sS -m 30 -X POST \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer <GITHUB_PAT>" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  https://api.github.com/repos/lixiaoyi13/ai-daily-brief/actions/workflows/daily.yml/dispatches \
  -d '{"ref":"main"}' \
  -w "\nHTTP %{http_code} %{time_total}s\n" >> /volume1/homes/admin/ai-daily-brief.log 2>&1
```

- `HTTP 204` = 触发成功；`401` = PAT 过期；日志写在 `homes/admin/ai-daily-brief.log`（File Station 可见）。
- PAT：classic token，勾 `public_repo` + `workflow` 两个 scope。
- 工作流收到 dispatch 后同样等到 08:00 才发送；今天已发过则自动跳过（去重）。
- GitHub 自己的 cron 保留兜底：NAS 没开机时仍会迟到补发。

---

## 七、变更记录：2026-11-23 修「旧闻连推三天」

**现象**：11-21、11-22、11-23 三天都推了 36氪 同一篇文章（Anthropic IPO，`/p/4077873869099904`，发布于 11-20 17:14）；11-22 同一事件还进了两条。

**根因**：
1. 36氪 RSS 的 `pubDate` 是 `2026-11-20 17:14:53  +0800`（双空格 + 空格分隔时区），`parsedate_to_datetime` 与 `fromisoformat` 都解析失败；
2. 原逻辑 `if pub and pub < since` 在 `pub is None` 时不判废，等于「没时间 = 永远新鲜」，24 小时窗口对 36氪 完全失效（30 条候选全过筛）；
3. `digest_state.json` 只记「今天是否已发」，不记发过哪些条目，跨天无去重；
4. 模型每次改写标题，本地按标题前 30 字去重拦不住同一事件的不同报道。

**改动**：
- `parse_dt()` 增加兜底正则（支持 `YYYY-MM-DD HH:MM:SS  +0800`）；
- 采集阶段**无发布时间一律丢弃**，日志打印丢弃条数（宁可少发，不发旧闻）；
- 状态文件增加 `recent`（近 7 天条目指纹：链接 + 源站标题），推送前过滤；
- 候选里新增「距今小时」，prompt 增加【时效】硬约束并要求输出 `event_key`，同事件同 key 只留一条；
- `select()` 增加三道闸：同 `event_key` 去重、归一化标题近似重复（difflib ≥ 0.9）、单一来源每日 ≤ 2 条；
- `norm_link()` 扩大追踪参数清理范围（`?f=rss`、`utm_*`、`from=` 等），同一篇稿子两次抓取指纹一致；
- 工作流新增 `dry_run` 输入（只打印不推送）。

---

## 八、变更记录：2026-12-02 修「旧稿换日期重发」

**现象**：12-02 第 1 条推「黄仁勋因丑闻辞去英伟达CEO职务」，但它其实是 TechCrunch 12-01 23:45(UTC) 重新发版的**滚动时间线**旧稿（正文最早条目 11-05，11-12 辞职、11-23 已复职、12-01 出席闭门听证）；而且这篇 11-20 已经推过一次（当时 URL 是 `/2026/11/19/` …）。

**根因**：
1. TechCrunch 把同一篇稿子从 `/2026/11/19/…` **301** 搬到 `/2026/12/01/…`，`article:published_time` 也刷成 12-01，RSS 的 `pubDate` 同样报新时间——上游层面就「是新的」；
2. 链接指纹含路径日期 → 搬家后哈希变了；标题也改了 → 标题指纹也变了；
3. 7 天记忆窗口：11-20 那条在 11-27 已被清理，今天查不到；
4. 摘要里 del（resignation）比 reinstatement 显眼，模型只写了「辞职」，与最新状态相反。

**改动**：
- `norm_link()` 去掉路径里的 `/YYYY/MM/DD/` 日期段 → 同一篇稿子搬家后指纹不变；
- `RECENT_DAYS` 7 → **30** 天，够覆盖「隔几周再发一次」的滚动稿；
- 新增 `is_recap()`：标题含 timeline / recap / roundup / as it happened / live updates / 时间线 / 回顾 / 盘点 / 大事记，或摘要自称 `as it happened` / `live updates` / `reverse-chronological` / `recap of` → 采集阶段直接丢弃；摘要只在有显式自称时才算命中，避免正文里一个「盘点」误伤正常新闻；
- prompt 增加【排除回顾稿】与【摘要写最新状态】（反转事件只能写当前状态）。

**验证**（2026-12-02 本机，Python 3.12.10）：
- `norm_link`：`/2026/11/19/x` 与 `/2026/12/01/x` → 同一指纹 `fcaebb8c0ba9b69f`；
- `is_recap`：TechCrunch 时间线稿 True；正常新闻（Ergo / SpaceX / OpenAI 定价）False；36氪 一篇正文含「盘点」的活动稿 **不再**误伤；
- 真实源复跑：36氪 命中 0 条、TechCrunch 命中 1 条（就是那篇时间线）；
- `--dry-run --fake-llm` 全量跑：TechCrunch 24h 内 14 条，丢弃回顾/时间线稿 1 条，候选 62 条，输出里已无该条；
- 30 天窗口：预置 11-20 的老 URL 指纹，今天的新 URL 能被它拦住（同一指纹）。

**已知代价**：指纹算法改了，历史 30 天记录里存的旧哈希（含日期段/旧标题）对不上新指纹，等于一次性重置；从 12-02 起重新累积。
