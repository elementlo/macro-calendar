#!/usr/bin/env python3
"""
合并五地区宏观经济日历，输出一份可订阅的 ICS。

为什么不是"只留 HIGH"：
  实测发现源数据的 HIGH 分级严重不一致 —— 美国核心 PCE、失业率、初请失业金、JOLTS、
  GDP 都是 MEDIUM；中国央行利率决议、进出口、PPI 也全是 MEDIUM；韩国连一条 HIGH 都没有。
  纯 HIGH 过滤会漏掉一半核心数据，韩国整块消失。

两种模式：
  --mode core   (默认) HIGH + 关键指标白名单内的 MEDIUM。推荐。
  --mode high   严格只保留 HIGH。会漏数据，仅用于极致精简。

用法：
  python3 build_merged_ics.py                 # 生成 macro_core.ics
  python3 build_merged_ics.py --mode high     # 生成 macro_high_only.ics
"""

import argparse
import re
import sys
import urllib.request
from datetime import datetime, timezone

BASE = "https://joaoalonsocasella.github.io/Economic_Calendar/macro-calendar/data/raw/ICS"

COUNTRIES = {
    "USA": "美国",
    "EUR": "欧元区",
    "CHN": "中国",
    "JPN": "日本",
    "KOR": "韩国",
}

# 核心指标白名单：MEDIUM 级别里真正影响市场的
CORE_PATTERNS = [
    r"Interest Rate Decision", r"Monetary Policy Statement", r"Monetary Policy Meeting",
    r"FOMC", r"Outlook Report",
    r"Gross Domestic Product", r"\bGDP\b",
    r"Consumer Price Index", r"\bCPI\b", r"Harmonized Index of Consumer Prices",
    r"Personal Consumption Expenditures", r"\bPCE\b",
    r"Nonfarm Payrolls", r"Unemployment Rate", r"Employment Change", r"Employment Cost",
    r"Retail Sales", r"Industrial Production",
    r"Trade Balance", r"Exports", r"Imports",
    r"Producer Price Index", r"\bPPI\b",
    r"\bPMI\b", r"Tankan",
    r"Jobless Claims", r"JOLTS",
    r"Foreign Exchange Reserves", r"FDI",
    r"Fixed Asset Investment", r"House Price Index",
]
CORE_RE = re.compile("|".join(CORE_PATTERNS), re.I)

# 中国金融数据白名单：源站把这些标成 LOW，必须单独放行
FIN_CN_PATTERNS = [
    r"New Loans",
    r"Money Supply", r"\bM0\b", r"\bM1\b", r"\bM2\b",
    r"Social Financing", r"Total Social Financing", r"\bTSF\b",
    r"House Price Index",          # 70 城房价，源站标 LOW
    r"Fixed Asset Investment",     # 固投，源站标 LOW
]
FIN_CN_RE = re.compile("|".join(FIN_CN_PATTERNS), re.I)

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


def unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text)


def parse_events(text):
    text = unfold(text)
    out = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        lines = [l.strip() for l in block.strip().split("\n") if l.strip()]
        uid = dtstart = dtend = summary = None
        extra = []
        for l in lines:
            if l.startswith("UID:"):
                uid = l[4:].strip()
            elif l.startswith("DTSTART"):
                dtstart = l.split(":", 1)[1].strip() if ":" in l else None
            elif l.startswith("DTEND"):
                dtend = l.split(":", 1)[1].strip() if ":" in l else None
            elif l.startswith("SUMMARY:"):
                summary = l[8:].strip()
            elif l.startswith(("DESCRIPTION:", "LOCATION:")):
                extra.append(l)
        if uid and dtstart and summary:
            out.append((uid, dtstart, dtend, summary, extra))
    return out


def keep(summary, mode, code=""):
    if mode == "high":
        return "(HIGH)" in summary
    if "(HIGH)" in summary:
        return True
    name = re.sub(r"\((HIGH|MEDIUM|LOW)\)\s*$", "", summary)
    if "(MEDIUM)" in summary:
        return bool(CORE_RE.search(name))
    # LOW 只在中国的金融指标上放行：源站把社融/M2/新增贷款标为 LOW，
    # 而其他国家 LOW 全是国债拍卖、CFTC 持仓等噪音，不能一并放行。
    if "(LOW)" in summary and code == "CHN":
        return bool(FIN_CN_RE.search(name))
    return False


def clean_summary(summary):
    return re.sub(r"\((HIGH|MEDIUM|LOW)\)\s*$", "", summary).strip()


def zh_summary(summary):
    """去掉影响等级后缀，再翻译成中文（苹果日历直接显示这个字段）。"""
    try:
        import i18n_zh
        return i18n_zh.translate(clean_summary(summary))
    except Exception:
        return clean_summary(summary)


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["core", "high"], default="core")
    args = ap.parse_args()

    out_name = "macro_high_only.ics" if args.mode == "high" else "macro_core.ics"
    cal_name = ("宏观数据发布日历·精简版(美/欧/中/日/韩)" if args.mode == "high"
                else "宏观数据发布日历(美/欧/中/日/韩)")

    events, stats = [], []
    for code, cn in COUNTRIES.items():
        try:
            raw = fetch(f"{BASE}/{code}.ics")
        except Exception as e:
            print(f"[WARN] {cn}({code}) 抓取失败: {e}", file=sys.stderr)
            continue
        parsed = parse_events(raw)
        kept = [e for e in parsed if keep(e[3], args.mode, code)]
        events.extend(kept)
        stats.append((cn, code, len(parsed), len(kept)))
        print(f"[OK] {cn}({code}) 原始 {len(parsed):>5} -> 保留 {len(kept):>4}")

    def sort_key(e):
        try:
            return datetime.strptime(e[1][:15], "%Y%m%dT%H%M%S")
        except Exception:
            return datetime(2100, 1, 1)

    events.sort(key=sort_key)

    # 并入国家统计局官方日程（补齐上游缺失的 CPI/PPI 12月、能源生产、房地产投资等）
    if args.mode == "core":
        try:
            import nbs_source
            import build_nbs_extra as nbs
            year, nbs_raw = nbs_source.load()
            if year:
                # 用上游已有事件构造去重索引，避免与统计局重叠指标重复
                existing = {}
                for uid, dtstart, _dtend, summary, _extra in events:
                    d = dtstart[:8]
                    existing.setdefault(d, []).append(summary)
                nbs_rows, skipped = nbs.generate_events(year, nbs_raw, existing)
                added = 0
                for start, end, title, level, raw_name, uid in nbs_rows:
                    events.append((uid, start, end, title, []))
                    added += 1
                print(f"[OK] 国家统计局({year}) 补充 {added} 条（去重跳过 {skipped} 条）")
                events.sort(key=sort_key)
            else:
                print("[WARN] 无法识别统计局日程表年份，跳过补充", file=sys.stderr)
        except Exception as e:
            print(f"[WARN] 统计局补充失败: {e}", file=sys.stderr)

    seen, uniq = set(), []
    for e in events:
        if e[0] in seen:
            continue
        seen.add(e[0])
        uniq.append(e)

    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Macro Highlights//CN//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        fold(f"X-WR-CALNAME:{cal_name}"),
        fold("X-WR-CALDESC:美国、欧元区、中国、日本、韩国宏观数据发布日程"),
        "X-WR-TIMEZONE:Asia/Shanghai",
        "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
        "X-PUBLISHED-TTL:PT12H",
    ]
    for uid, dtstart, dtend, summary, extra in uniq:
        # NBS 补充事件的 DESCRIPTION 已在 build_nbs_extra 里写好，不覆盖
        desc = ("数据源 国家统计局官方发布日程 | 北京时间换算"
                if uid.startswith("nbs-")
                else "数据源 joaoalonsocasella/Economic_Calendar (MIT) | UTC 存储，由客户端转本地时区")
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{now}",
            f"DTSTART:{dtstart}",
            f"DTEND:{dtend or dtstart}",
            fold(f"SUMMARY:{zh_summary(summary)}"),
            fold(f"DESCRIPTION:{desc}"),
        ]
        lines += [fold(x) for x in extra]
        lines += ["TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")

    with open(out_name, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(lines) + "\r\n")

    print(f"\n[完成] {out_name} 共 {len(uniq)} 条")
    for cn, code, total, kept in stats:
        print(f"  {cn:6} {code}  {kept:>4} 条")


if __name__ == "__main__":
    main()