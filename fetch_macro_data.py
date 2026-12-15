#!/usr/bin/env python3
"""把 NeoData 抓到的数值合并成页面数据 macro_data.json。

## 架构决策（重要，别再走回头路）

早期版本以 macro_core.ics 的事件为主表，用 NeoData 数值去「填空」。
实测发现这条路不通：

  日历 2026 年只有 304 个有事件的日期，且 2026 年每月仅 11–15 条（上游源
  只稳定提供未来 12 个月）。而 NeoData 有大量真实发布日（如 2026-11-06 美国
  非农、2026-12-04 美国失业率）根本不在日历里 —— 47 行 NeoData 数据能挂上，
  34 行挂不上。

所以改为 **NeoData 为主表**：
  页面显示什么，由「有数值的发布事件」决定；日历只用来补充 NeoData 没有的
  事件（主要是国家统计局的发布日程，以及央行会议这类无数值的事件）。

主表来源优先级：
  1. NeoData 有数值的发布（released / pending）→ 必显示
  2. 日历里有、但 NeoData 无对应数值的事件 → 标记为 event，可选显示
  3. 日历里有、NeoData 也没有的事件 → 不显示（避免满屏「无数据」）
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import macro_indicators as MI

ICS = Path("macro_core.ics")
RAW = Path("nd_raw.json")
OUT = Path("macro_data.json")

PENDING = {"未公布", "", '""', "None", "-", "—", "N/A", "n/a"}
BJ = timezone(timedelta(hours=8))

# 重要性归一：NeoData 用中文档位，统一成 1/2/3 便于前端筛选
IMP_MAP = {"非常重要": 3, "高": 3, "重要": 2, "中": 2, "不重要": 1, "低": 1}


def norm_importance(v):
    s = str(v or "").strip()
    if s in IMP_MAP:
        return IMP_MAP[s]
    try:
        n = int(s)
        return n if 1 <= n <= 3 else 2
    except (TypeError, ValueError):
        return 2


# ---------- 数值清洗 ----------

def clean(v):
    """去掉空值与未公布标记，返回 (值, 是否待公布)。"""
    s = str(v if v is not None else "").strip().strip('"').strip()
    if s in PENDING:
        return None, True
    return s, False


def tidy_num(v):
    """把 4.100000 / 0.400000 这类多余小数位收干净。"""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    if f == int(f) and abs(f) < 1e15:
        return str(int(f))
    s = f"{f:.4f}".rstrip("0").rstrip(".")
    return s


def tidy_name(name):
    """压缩冗长的 NeoData 指标名，同时保留区分度。

    关键：必须保留「年率 / 月率 / 季率」这类周期标记，否则同一天的
    CPI 年率和月率会变成两个同名条目，无法区分。

    例：
      中国9月CPI年率(%)                        → CPI 年率
      中国9月CPI月率(%)                        → CPI 月率
      美国9月CPI:1982-1984年=100:季调:环比(%)   → CPI 环比（季调）
      美国9月非农就业人口变动季调后(万)           → 非农就业人口变动（季调后）
    """
    s = name or ""
    for r in ("美国", "中国", "欧元区", "日本", "韩国"):
        if s.startswith(r):
            s = s[len(r):]
            break
    s = re.sub(r"^(\d{1,2}月|第[一二三四]季度|\d{4}年)", "", s)

    # 先抓周期标记（年率/月率/季率/环比/同比）
    period = ""
    if re.search(r"年率", s):
        period = "年率"
    elif re.search(r"月率", s):
        period = "月率"
    elif re.search(r"季率", s):
        period = "季率"

    # CPI/PPI/PCE 系列：解析内部口径串
    m = re.match(r"^(核心)?(CPI|PPI|PCE)(.*)$", s)
    if m:
        core = "核心" if m.group(1) else ""
        base = core + m.group(2)
        tail = m.group(3) or ""
        tags = []
        if "非季调" in tail:
            tags.append("非季调")
        elif "季调" in tail:
            tags.append("季调")
        for kw in ("环比", "同比", "年率", "月率", "季率"):
            if kw in tail and kw not in tags:
                tags.append(kw)
        if "当期" in tail and not any("同比" in t for t in tags):
            tags.append("同比")
        if not tags and period:
            tags.append(period)
        if "年初至今" in s:
            tags.append("年初至今")
        return f"{base} {' '.join(tags)}".strip() if tags else base

    # 非 CPI/PPI 系列：去掉单位括号与冗余后缀，保留周期与年初至今
    s = re.sub(r"\((%,|亿元|万人|万|点|%|亿美元|亿|美元|万户)\)\s*$", "", s)
    s = s.replace(":当期", "")
    # 冒号串转中文括号：失业率:U3:季调 → 失业率 U3（季调）
    m2 = re.match(r"^([^:]+)((?::[^:]+)+)$", s)
    if m2:
        head, tail = m2.group(1), m2.group(2)
        parts = [p for p in tail.split(":") if p]
        tags = [p for p in parts if p in ("季调", "非季调", "年初至今")]
        others = [p for p in parts if p not in tags]
        s = head
        if others:
            s += " " + " ".join(others)
        if tags:
            s += "（" + "、".join(tags) + "）"
    if period and period not in s:
        s = s + " " + period
    return s.strip()


def extract_unit(name):
    m = re.search(r"\((%,|亿元|万人|万|点|%|亿美元|亿|美元|万户|万人)\)\s*$", name or "")
    return m.group(1) if m else None


def surprise(pred, cur):
    """实际 vs 预期。只表示方向，不表示好坏。"""
    if pred is None or cur is None:
        return None
    try:
        p, c = float(pred), float(cur)
    except (TypeError, ValueError):
        return None
    if p == 0:
        return "inline" if c == 0 else ("up" if c > 0 else "down")
    d = (c - p) / abs(p)
    if abs(d) < 1e-9:
        return "inline"
    return "up" if d > 0 else "down"


# ---------- 日历事件（补充来源） ----------

def parse_ics(path):
    raw = path.read_bytes().decode("utf-8").replace("\r\n ", "").replace("\n ", "")
    out = []
    for block in raw.split("BEGIN:VEVENT")[1:]:
        dm = re.search(r"DTSTART:(\d{8})T(\d{4})", block)
        sm = re.search(r"SUMMARY:(.*)", block)
        if not (dm and sm):
            continue
        try:
            utc = datetime(int(dm.group(1)[:4]), int(dm.group(1)[4:6]),
                           int(dm.group(1)[6:]), int(dm.group(2)[:2]),
                           int(dm.group(2)[2:]), tzinfo=timezone.utc)
            out.append((utc.astimezone(BJ).strftime("%Y-%m-%d"),
                        utc.astimezone(BJ).strftime("%H:%M"),
                        sm.group(1).strip()))
        except ValueError:
            continue
    return out


# ---------- 历史值合并（防回填延迟丢值） ----------

def load_prev_actuals():
    """读取上一版 macro_data.json，建立 (日期, 指标名) → 实际值 的索引。

    为什么需要：NeoData 对已发布事件存在**回填延迟**——22:30 抓取时可能仍返回
    「未公布」，次日才补上。若不合并，某次抓取偶发缺失会把已有的实际值抹掉。
    """
    if not OUT.exists():
        return {}
    try:
        old = json.loads(OUT.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    idx = {}
    for day in old.get("days", []):
        d = day.get("date")
        for e in day.get("events", []):
            if e.get("status") == "released" and e.get("actual") is not None:
                idx[(d, e.get("indicator") or e.get("summary"))] = {
                    "actual": e["actual"],
                    "surprise": e.get("surprise"),
                }
    return idx


# ---------- 主流程 ----------

def main():
    if not RAW.exists():
        sys.exit("缺少 nd_raw.json")
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    prev_idx = load_prev_actuals()

    days = {}
    used = set()          # 已被 NeoData 占用的 (日期, 地区) 组合，用于日历去重
    released = pending = backfilled = 0

    # === 主表：NeoData 发布事件 ===
    for rec in raw:
        q = rec.get("query", "")
        ctry = rec.get("country", "")
        for r in rec.get("rows", []):
            date = (r.get("date") or "").replace("/", "-").strip()
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
                continue
            name = (r.get("name") or "").strip()
            if not name:
                continue

            prev_v, _ = clean(r.get("previous"))
            pred_v, pred_pending = clean(r.get("predict"))
            cur_v, cur_pending = clean(r.get("current"))

            prev_v, pred_v = tidy_num(prev_v), tidy_num(pred_v)
            if not cur_pending:
                cur_v = tidy_num(cur_v)

            # 三个值全空的行没有展示价值
            if prev_v is None and pred_v is None and cur_v is None:
                continue

            status = "pending" if cur_pending else "released"
            ind_name = tidy_name(name)

            # 本次抓取缺值但历史上有值 → 用历史值补上（NeoData 回填延迟）
            if status == "pending":
                hit = prev_idx.get((date, ind_name))
                if hit:
                    cur_v = hit["actual"]
                    cur_pending = False
                    status = "released"
                    backfilled += 1

            if status == "released":
                released += 1
            else:
                pending += 1

            ev = {
                "summary": f"{ctry} {ind_name}",
                "time": (r.get("time") or "").strip()[:5],
                "indicator": ind_name,
                "raw_name": name,
                "previous": prev_v,
                "forecast": pred_v,
                "actual": None if cur_pending else cur_v,
                "unit": extract_unit(name),
                "importance": norm_importance(r.get("importance")),
                "surprise": surprise(pred_v, cur_v) if status == "released" else None,
                "status": status,
                "source": "neodata",
            }
            days.setdefault(date, []).append(ev)
            used.add((date, ctry))

    # === 补充：日历里 NeoData 没覆盖到的事件 ===
    added_event = 0
    if ICS.exists():
        for date, hm, summary in parse_ics(ICS):
            region = MI.region_of(summary)
            if region and (date, region) in used:
                continue          # 该日该地区已有 NeoData 数据，跳过
            if MI.is_event_only(summary):
                ev = {
                    "summary": summary, "time": hm, "indicator": None,
                    "previous": None, "forecast": None, "actual": None,
                    "unit": None, "importance": 2, "surprise": None,
                    "status": "event", "source": "calendar",
                }
                days.setdefault(date, []).append(ev)
                added_event += 1

    for v in days.values():
        v.sort(key=lambda x: (x["time"] or "99:99", x["summary"]))

    out_days = [{"date": d, "events": days[d]} for d in sorted(days)]
    total = sum(len(v) for v in days.values())
    stats = {
        "events": total,
        "released": released,
        "pending": pending,
        "event_only": added_event,
        "backfilled": backfilled,
        "days": len(out_days),
        "regions": {},
    }
    for d in out_days:
        for e in d["events"]:
            r = MI.region_of(e["summary"]) or "其他"
            stats["regions"][r] = stats["regions"].get(r, 0) + 1

    payload = {
        "generated_at": datetime.now(BJ).isoformat(timespec="seconds"),
        "stats": stats,
        "days": out_days,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[OK] {OUT}")
    print(f"     条目 {total}（已公布 {released} / 待公布 {pending} / 事件 {added_event}）")
    if backfilled:
        print(f"     其中 {backfilled} 条实际值由上一版数据回补（NeoData 回填延迟）")
    print(f"     覆盖 {len(out_days)} 天｜地区 {stats['regions']}")
    if out_days:
        print(f"     时间范围 {out_days[0]['date']} → {out_days[-1]['date']}")


if __name__ == "__main__":
    main()
