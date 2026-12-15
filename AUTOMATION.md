# 宏观数据抓取任务（供 WorkBuddy 定时任务调用）

本文件是「宏观数据更新」定时任务的操作手册。任务每天 22:30 运行。

## 目标

把 NeoData 的经济数据日历数值（前值 / 预期 / 实际）抓到本地，
合并进 `macro_core.ics` 的事件，产出 `macro_data.json` 供 `index.html` 展示。

## 硬约束（踩过的坑，务必遵守）

1. **必须用 MCP 工具 `mcp__neodata__macro_calendar`，不要用 `query.py`。**
   `query.py` 走自然语言模糊搜索，会串数据：实测「中国初请失业金」返回 98 行美国数据。
   MCP 工具带 `country` 参数，同样的查询正确返回空。

2. **查询词必须带 `country` 参数单独传，不要把国家名拼进 query。**
   正确：`query="CPI", country="中国"`
   错误：`query="中国CPI"`（虽然有时能work，但 country 参数才保证地区准确）

3. **`importance` 要传 `"1,2,3"`。** 默认只返回 2,3，会漏掉部分指标（如 CPI 月率标为 1）。

4. **时间窗口取「过去 60 天 + 未来 60 天」。**
   太短会漏掉刚发布的数据，太长会拉回大量噪音细项。

5. **抓完必须落盘成 `nd_raw.json`，再跑 `fetch_macro_data.py`。**
   不要把数据直接手写进 `macro_data.json`，匹配逻辑在脚本里。

6. **必须连跑两次 `fetch_macro_data.py`（或在次日再跑一次）。**
   NeoData 对已发布事件的 `current_value` 是**陆续回填**的：22:30 抓取时，
   当天早些时候（如 07:50 日本短观、16:00 中国社融）公布的数据可能仍返回
   「未公布」，次日才补齐。这是数据源特性，不是抓取失败。
   脚本内置了「用上一版 `macro_data.json` 回补」的逻辑，所以**不要删旧文件再生成**，
   否则会丢掉已抓到的实际值。

## 已知的数据源特性

- **实际值回填延迟**：实测 2026-12-14 的日本短观（07:50 发布）和中国社融
  （16:00 发布），在当日 22:36 抓取时仍是「未公布」，次日 10:54 才有值。
  因此页面会注明「当天较晚公布的数据可能要等次日」。
- **未来事件基本没有预期值**：`predict_value` 常为 `"\"\""`，属正常。
- **数据覆盖约到 2027-01**，比 `macro_core.ics` 的 2027-12 短。

## 执行步骤

### 第 1 步：获取凭证

调用 `connect_cloud_service`（无参数），拿到 `tempToken`。
若 `tempToken` 为空则用 `token`。然后保存：

```bash
python3 ~/.workbuddy/skills/neodata-financial-search/scripts/query.py --save-token "<凭证>"
```

> 凭证 12 小时有效。MCP 工具调用本身走会话鉴权，通常不需要显式传 token；
> 但 `fetch_macro_data.py` 不联网，所以这一步主要是保证 MCP 工具可用。

### 第 2 步：按对照表批量查询

读 `macro_indicators.py` 的 `QUERY_FAMILIES`，对每个 (查询词, 地区) 组合调用
`mcp__neodata__macro_calendar`：

```
query=<查询词>
country=<地区>
start_date=<今天-60天>
end_date=<今天+60天>
importance="1,2,3"
```

把每个返回的 `result` 数组按下面格式累积：

```json
{"query": "CPI", "country": "中国", "rows": [
  {"date": "2026/11/09", "time": "09:30", "importance": "重要",
   "name": "中国10月CPI年率(%)", "region": "中国",
   "previous": "0.9", "predict": "0.8", "current": "0.7"}
]}
```

字段名要从 MCP 返回的 `previous_value` / `predict_value` / `current_value`
改写成 `previous` / `predict` / `current`。

**合并策略**：若某 (query, country) 已有旧数据，用新结果**替换**（不是追加），
但若新结果为空数组，**保留旧数据**（避免接口临时故障清空历史）。

### 第 3 步：生成页面数据

```bash
cd <仓库目录>
python3 fetch_macro_data.py
```

输出应包含匹配率。若匹配率相比上次骤降（如从 30% 掉到 2%），
说明抓取有问题，**不要提交**，在任务日志里报告。

### 第 4 步：提交

```bash
git add macro_data.json nd_raw.json
git commit -m "chore: 更新宏观数据 $(date +%F)"
```

**推送必须显式用 HTTPS 地址。** 仓库的 `origin` 配的是 SSH（`git@github.com:...`），
沙箱拒绝读取 `~/.ssh/`，裸 `git push` / `git fetch origin` 会报
`Permission denied (publickey)`：

```bash
TOKEN=$(gh auth token)
test -n "$TOKEN" || { echo "token 为空，中止"; exit 1; }

git fetch "https://x-access-token:${TOKEN}@github.com/elementlo/macro-calendar.git" main
git rebase FETCH_HEAD
GIT_TERMINAL_PROMPT=0 git push "https://x-access-token:${TOKEN}@github.com/elementlo/macro-calendar.git" main
```

> **关于 `Invalid username or token`（2026-12-15 已查清，别再误判）**
>
> `gh auth token` 返回的是 `gho_` 前缀的 OAuth token，**它可以正常用于 git HTTPS push**，
> 不是问题所在。实测对照：
>
> | 输入 | `push --dry-run` 结果 |
> |---|---|
> | 真实 `gho_` token | `rejected (fetch first)` ← 鉴权通过，只是远端有新提交 |
> | 故意写错的 token | `Invalid username or token` |
> | 空 token | `Invalid username or token` |
>
> 所以报这个错时**先检查 `$TOKEN` 是否为空**。最常见的成因是把
> `TOKEN=$(gh auth token)` 写进 `&&` 长链里，前面的命令（如 `git commit` 无变更）
> 返回非 0，链断在赋值之前，后面的 `git push` 用 `;` 照常执行 → 展开成
> `https://x-access-token:@github.com/...` → 空 token → 这个报错。
>
> 另外注意：`git ls-remote` 读公开仓库**不校验 token**，用错误 token 也能成功，
> 不能用它来验证 token 有效性。要验证就用 `push --dry-run`。

若被远端 Action 抢先提交，先 fetch + rebase 再推。
`macro_data.json` 冲突时**重新跑 `fetch_macro_data.py` 再 add**，不要手工解冲突。

## 失败处置

| 现象 | 处置 |
|---|---|
| MCP 返回 401 / TOKEN_EXPIRED | 重跑第 1 步拿新凭证，重试 1 次 |
| 某查询返回空数组 | 正常（该指标该时段无数据），跳过 |
| 匹配率骤降 | 不提交，报告「抓取异常」并附上失败查询列表 |
| git push 被拒 | fetch + rebase 后重试 1 次 |
| 全部失败 | 不提交，只写日志。宁可这天没更新，也不要提交空数据 |

## 不要做的事

- ❌ 不要把数值写进 `macro_core.ics`（日历只放时间，数值在页面）
- ❌ 不要修改 `macro_core.ics` 或 `nbs_extra.ics`（那是另一个 Action 的产物）
- ❌ 不要动股探报告（完全独立的任务）
- ❌ 不要编造缺失的数值，`no_data` 状态是正确的
