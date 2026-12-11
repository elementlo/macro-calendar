#!/usr/bin/env python3
"""
用国家统计局官方日程表生成补充 ICS，补齐上游源站缺失的中国指标。

补什么（相对 joaoalonsocasella/Economic_Calendar 的缺口）：
  - CPI / PPI：源站 2026 年 12 月整月缺失，官方有
  - 能源生产情况：源站完全没有
  - 房地产开发和销售：源站完全没有（房价指数不等于房地产开发投资）
  - 工业经济效益（工业企业利润）：源站完全没有
  - 全国居民收支（季度）：源站完全没有
  - 全国工业产能利用率（季度）：源站完全没有
  - 规模以上文化及相关产业（季度）：源站完全没有
  - 季度主要行业增加值：源站完全没有
  - 国民经济运行情况 / 统计公报：源站无对应条目

去重策略：
  与主日历重叠的指标（工业增加值、社零、PMI、房价指数、固投），
  若同一天同一指标已存在于 macro_core.ics，则跳过，避免日历里出现重复条目。

输出：nbs_extra.ics（独立订阅），同时供 build_merged_ics.py 合并进主日历。
"""

import re
import sys
from datetime import datetime, timezone

import nbs_source

try:
    import i18n_zh
except Exception:  # 翻译模块缺失时降级为原始标题
    i18n_zh = None

OUT = "nbs_extra.ics"

# 统计局指标 -> (事件标题, 是否与主日历重叠需去重, 级别)
# 级别用于和主日历统一观感，仅写进 DESCRIPTION，不影响筛选
MAPPING = {
    "国民经济运行情况": ("CNY 国民经济运行情况(季度/月度GDP)", False, "HIGH"),
    "2025年国民经济和社会发展统计公报": ("CNY 统计公报", False, "MEDIUM"),
    "季度主要行业增加值初步核算报告": ("CNY 季度主要行业增加值", False, "MEDIUM"),
    "采购经理指数月度报告": ("CNY 官方PMI", True, "HIGH"),
    "居民消费价格指数月度报告": ("CNY 居民消费价格指数CPI", False, "HIGH"),
    "工业生产者价格指数月度报告": ("CNY 工业生产者价格指数PPI", False, "HIGH"),
    "规模以上工业生产月度报告": ("CNY 规模以上工业增加值", True, "HIGH"),
    "能源生产情况月度报告": ("CNY 能源生产情况", False, "MEDIUM"),
    "固定资产投资（不含农户）月度报告": ("CNY 固定资产投资", True, "MEDIUM"),
    "房地产开发和销售情况月度报告": ("CNY 房地产开发和销售", False, "MEDIUM"),
    "社会消费品零售总额月度报告": ("CNY 社会消费品零售总额", True, "HIGH"),
    "全国居民收支情况季度报告": ("CNY 全国居民收支情况", False, "MEDIUM"),
    "全国工业产能利用率季度报告": ("CNY 工业产能利用率", False, "MEDIUM"),
    "商品住宅销售价格指数月度报告": ("CNY 70城商品住宅销售价格指数", True, "MEDIUM"),
    "工业经济效益月度报告": ("CNY 工业企业利润(工业经济效益)", False, "MEDIUM"),
    "规模以上文化及相关产业生产经营季度报告": ("CNY 文化及相关产业", False, "LOW"),
}

# 与主日历去重时用的关键词（主日历里的写法）
DEDUP_KEYWORDS = {
    "采购经理指数月度报告": ["NBS Manufacturing PMI", "NBS Non-Manufacturing PMI"],
    "规模以上工业生产月度报告": ["Industrial Production"],
    "固定资产投资（不含农户）月度报告": ["Fixed Asset Investment"],
    "社会消费品零售总额月度报告": ["Retail Sales"],
    "商品住宅销售价格指数月度报告": ["House Price Index"],
}


def load_existing(path="macro_core.ics"):
    """读主日历，返回 {日期: [summary...]} 用于去重。

    跳过 UID 以 nbs- 开头的事件——那是本脚本自己上一轮写入的，
    若不排除，第二次运行会把 NBS 条目当成"上游已有"而全部跳过。
    """
    try:
        raw = open(path, encoding="utf-8", newline="").read()
    except FileNotFoundError:
        return {}
    u = re.sub(r"\r?\n[ \t]", "", raw)
    out = {}
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", u, re.S):
        uid = re.search(r"UID:(.*)", block)
        if uid and uid.group(1).strip().startswith("nbs-"):
            continue
        d = re.search(r"DTSTART[^:]*:(\d{8})", block)
        s = re.search(r"SUMMARY:(.*)", block)
        if d and s:
            out.setdefault(d.group(1), []).append(s.group(1).strip())
    return out


def generate_events(year, events, existing=None):
    """把统计局原始事件转成 (start, end, title, level, raw_name, uid) 列表。

    existing 为 None 时不去重（供 build_merged_ics 统一去重）。
    """
    from datetime import timedelta

    rows, skipped = [], 0
    for mo, day, hhmm, raw_name in events:
        if raw_name not in MAPPING:
            continue
        title, need_dedup, level = MAPPING[raw_name]
        date_key = f"{year}{mo:02d}{day:02d}"

        if existing is not None and need_dedup:
            kws = DEDUP_KEYWORDS.get(raw_name, [])
            same_day = existing.get(date_key, [])
            if any(k in s for s in same_day for k in kws):
                skipped += 1
                continue

        hh, mm = int(hhmm[:2]), int(hhmm[3:])
        utc_h = (hh - 8) % 24
        if hh < 8:
            dt = datetime(year, mo, day) + timedelta(days=-1)
            dstr = dt.strftime("%Y%m%d")
        else:
            dstr = date_key

        start = f"{dstr}T{utc_h:02d}{mm:02d}00Z"
        end_h, end_m = utc_h, mm + 30
        if end_m >= 60:
            end_m -= 60
            end_h = (end_h + 1) % 24
        end = f"{dstr}T{end_h:02d}{end_m:02d}00Z"

        uid = f"nbs-{year}{mo:02d}{day:02d}-{abs(hash(title)) % 10**8}@elementlo.github.io"
        rows.append((start, end, title, level, raw_name, uid))

    rows.sort(key=lambda r: r[0])
    return rows, skipped


def fold(line, limit=73):
    if len(line.encode("utf-8")) <= limit:
        return line
    parts, buf, count = [], [], 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if count + n > limit:
            parts.append("".join(buf))
            buf, count = [ch], n
        else:
            buf.append(ch)
            count += n
    if buf:
        parts.append("".join(buf))
    return ("\r\n ").join(parts)


def build():
    year, events = nbs_source.load()
    if not year:
        print("[ERROR] 无法识别日程表年份", file=sys.stderr)
        return 1

    existing = load_existing()
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    rows, skipped = generate_events(year, events, existing)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//NBS China Official//CN//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        fold("X-WR-CALNAME:中国统计局官方发布日程"),
        fold("X-WR-CALDESC:国家统计局主要统计信息发布日程表，补齐第三方源缺失的指标"),
        "X-WR-TIMEZONE:Asia/Shanghai",
        "REFRESH-INTERVAL;VALUE=DURATION:P7D",
        "X-PUBLISHED-TTL:P7D",
    ]
    for start, end, title, level, raw_name, uid in rows:
        zh_title = i18n_zh.translate(title) if i18n_zh else title
        zh_level = {"HIGH": "高", "MEDIUM": "中", "LOW": "低"}.get(level, level)
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{now}",
            f"DTSTART:{start}",
            f"DTEND:{end}",
            fold(f"SUMMARY:{zh_title}"),
            fold(f"DESCRIPTION:来源 国家统计局 {year} 年发布日程表 | 原表条目：{raw_name} | 重要度 {zh_level} | 时间为北京时间换算"),
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(lines) + "\r\n")

    print(f"[OK] {OUT} 生成 {len(rows)} 条（去重跳过 {skipped} 条）")
    by_name = {}
    for r in rows:
        by_name[r[4]] = by_name.get(r[4], 0) + 1
    for n, c in sorted(by_name.items(), key=lambda x: -x[1]):
        print(f"     {c:>3}× {n}")
    return 0


if __name__ == "__main__":
    sys.exit(build())