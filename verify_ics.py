#!/usr/bin/env python3
"""校验生成的 ICS 是否符合 RFC 5545，不合格则退出码 1 让 CI 失败。"""

import sys

try:
    from icalendar import Calendar
except ImportError:
    print("缺少 icalendar，跳过深度校验")
    sys.exit(0)

FILE = "macro_core.ics"
EXTRA = "nbs_extra.ics"
errors = []

raw = open(FILE, "rb").read()
text = raw.decode("utf-8")

# 1. 换行必须 CRLF
bare_lf = text.count("\n") - text.count("\r\n")
if bare_lf:
    errors.append(f"存在 {bare_lf} 个裸 LF，RFC 5545 要求 CRLF")

# 2. 每行不超过 75 字节
long_lines = [l for l in text.split("\r\n") if len(l.encode("utf-8")) > 75]
if long_lines:
    errors.append(f"存在 {len(long_lines)} 行超过 75 字节")

# 3. 必须能被标准库解析
try:
    cal = Calendar.from_ical(raw)
except Exception as e:
    errors.append(f"icalendar 解析失败: {e}")
    cal = None

events = []
if cal:
    events = [c for c in cal.walk() if c.name == "VEVENT"]

# 4. BEGIN/END 配对
if text.count("BEGIN:VEVENT") != text.count("END:VEVENT"):
    errors.append("VEVENT 起止标签不配对")

# 5. 事件数量下限（防止上游改版导致空文件）
if len(events) < 300:
    errors.append(f"事件数仅 {len(events)}，低于 300 条下限，疑似上游异常")

# 6. 五个地区都必须有
codes = {"USD": 0, "EUR": 0, "CNY": 0, "JPY": 0, "KRW": 0}
for e in events:
    s = str(e.get("SUMMARY", ""))
    if s[:3] in codes:
        codes[s[:3]] += 1
for k, v in codes.items():
    if v == 0:
        errors.append(f"{k} 无任何事件")

# 7. 每条事件都要有 UID 和 DTSTART
for e in events:
    if not e.get("UID"):
        errors.append("存在缺 UID 的事件")
        break
for e in events:
    if not e.get("DTSTART"):
        errors.append("存在缺 DTSTART 的事件")
        break

print(f"事件总数: {len(events)}")
print("地区分布: " + ", ".join(f"{k}={v}" for k, v in codes.items()))

# 8. 中国 CPI 连续性：2026 由统计局补、2027 由上游供，中间不能断
cny_cpi = sorted({str(e.get("DTSTART").dt)[:7] for e in events
                  if str(e.get("SUMMARY", "")).startswith("CNY")
                  and ("Consumer Price Index" in str(e.get("SUMMARY", ""))
                       or "消费价格" in str(e.get("SUMMARY", "")))})
if len(cny_cpi) < 20:
    errors.append(f"中国 CPI 仅覆盖 {len(cny_cpi)} 个月，疑似断层: {cny_cpi}")

# 9. 统计局独立日历
try:
    eraw = open(EXTRA, "rb").read()
    etext = eraw.decode("utf-8")
    if etext.count("\n") - etext.count("\r\n"):
        errors.append(f"{EXTRA} 存在裸 LF")
    ecal = Calendar.from_ical(eraw)
    eevs = [c for c in ecal.walk() if c.name == "VEVENT"]
    print(f"{EXTRA}: {len(eevs)} 条")
    if len(eevs) < 50:
        errors.append(f"{EXTRA} 事件数仅 {len(eevs)}，低于 50 条下限")
except FileNotFoundError:
    errors.append(f"{EXTRA} 未生成")
except Exception as e:
    errors.append(f"{EXTRA} 解析失败: {e}")

if errors:
    print("\n校验失败:")
    for e in errors:
        print("  ✗", e)
    sys.exit(1)

print("\n✓ 校验通过")