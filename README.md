# 宏观数据发布日历（美 / 欧 / 中 / 日 / 韩）

一份可订阅的宏观经济数据发布日历，覆盖**美国、欧元区、中国、日本、韩国**五个地区，
以 ICS (iCalendar) 格式发布，可直接订阅到 Apple 日历、Google 日历、Outlook 等。

## 订阅地址

```
https://elementlo.github.io/macro-calendar/macro_core.ics
```

- **Apple 日历**：文件 → 新建日历订阅，粘贴上面的地址
- **Google 日历**：左侧「其他日历」→ 加号 → 从网址添加，粘贴上面的地址
- **Outlook**：添加日历 → 从 Internet 订阅，粘贴上面的地址

客户端每 12 小时自动刷新一次（文件内已声明 `REFRESH-INTERVAL:PT12H`）。
上游数据每天更新，本仓库通过 GitHub Actions 每天 UTC 10:00 重新生成。

## 为什么不是"只保留 HIGH"

源数据的影响等级分级严重不一致，实测（2026-12-11）：

| 地区 | 严格 HIGH | 本项目（HIGH + 关键白名单） | 差异原因 |
|---|---|---|---|
| 美国 | 286 | 582 | 核心 PCE、失业率、初请失业金、JOLTS、GDP 均为 MEDIUM |
| 欧元区 | 139 | 279 | GDP、HICP 核心通胀、失业率为 MEDIUM |
| 中国 | 94 | 229 | 央行利率决议、进出口、PPI、M2、新增贷款为 MEDIUM/LOW |
| 日本 | 65 | 220 | GDP、CPI、失业率为 MEDIUM |
| 韩国 | **0** | 16 | 源数据一条 HIGH 都没有，连央行议息也只标 MEDIUM |

若严格只留 HIGH：中国 13 次央行议息全部消失，韩国整块归零。因此本项目默认采用
`core` 模式 = **HIGH + 关键指标白名单内的 MEDIUM + 中国金融类 LOW**。

## 中国金融数据的实际情况

| 指标 | 是否包含 | 说明 |
|---|---|---|
| 新增贷款 | ✅ 13 条/年 | 源站标 LOW，已单独放行 |
| M2 同比 | ✅ 13 条/年 | 源站标 LOW，已单独放行 |
| 社融 (TSF) | ❌ **源站不提供** | 白名单已预留匹配规则，上游一旦提供即自动收录 |
| M0 / M1 | ❌ **源站不提供** | 同上 |

社融、M0、M1 在源站（MarketPulse）根本没有条目，不是被过滤掉的。若需要这三项，
需要另接中国人民银行官网或 Wind/Choice 等数据源，本项目不含。

## 已知局限

1. **时间精度是惯例值，不是官方精确时刻**。例如央行决议标为北京时间 09:15、
   统计局数据标为 10:00，实际发布常有出入。**当日期用可靠，当精确时刻用不可靠。**
2. **中国 1 月数据偏少**。统计局 1 月不发布工业增加值、固定资产投资等，源数据如实反映。
3. **韩国覆盖薄**。仅 16 条/年（议息 + GDP），CPI、贸易帐等在源站被标 LOW 未收录。
4. **上游为第三方抓取**。数据源自 MarketPulse 经济日历，非官方 API，偶有缺漏。

## 数据来源

- 上游：[joaoalonsocasella/Economic_Calendar](https://github.com/joaoalonsocasella/Economic_Calendar)（MIT）
- 其数据抓取自 MarketPulse 经济日历，GitHub Actions 每日更新
- 本项目只做筛选与合并，不改动时间与事件内容

## 本地生成

```bash
pip install icalendar
python build_merged_ics.py            # core 模式，生成 macro_core.ics
python build_merged_ics.py --mode high  # 严格 HIGH（韩国会变成 0 条）
python verify_ics.py                  # 校验格式
```

## 许可

筛选脚本 MIT。日历数据版权归上游项目及其数据来源所有。