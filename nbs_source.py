#!/usr/bin/env python3
"""
抓取并解析国家统计局「主要统计信息发布日程表」。

页面结构（关键，别被坑）：
  https://www.stats.gov.cn/sj/fbrc/  -> JS 跳转到 ./bnxxfb/
  表格是「两行制」：每个指标占两行 <tr>，第一行是日期（如 15/二），
  第二行是时刻（如 10:00）。序号和内容两列用 rowspan=2 跨两行。
  时刻行的 <td> 数量少于 12，因为空月份（……）不占位，
  所以时刻必须按「非空日期」的出现顺序对齐，不能按列索引硬对。

输出：事件列表 [(YYYY-MM-DD, HH:MM, 指标名)]
"""

import re
import urllib.request

URL = "https://www.stats.gov.cn/sj/fbrc/bnxxfb/"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"


def fetch_html(url=URL):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _cells(tr_html):
    """取一行里所有 td/th 的纯文本。"""
    out = []
    for m in re.finditer(r"<t[dh][^>]*>(.*?)</t[dh]>", tr_html, re.S):
        txt = re.sub(r"<[^>]+>", "", m.group(1))
        txt = txt.replace("&nbsp;", " ").replace("\u00a0", " ")
        out.append(re.sub(r"\s+", " ", txt).strip())
    return out


def parse(html):
    """返回 (year, [(month, day, time, name)])"""
    m = re.search(r"(20\d{2})\s*年国家统计局主要统计信息发布日程表", html)
    year = int(m.group(1)) if m else None

    tables = re.findall(r"<table.*?</table>", html, re.S)
    if not tables:
        raise RuntimeError("页面里找不到表格，可能页面结构变了")
    table = max(tables, key=len)
    rows = re.findall(r"<tr.*?</tr>", table, re.S)

    events = []
    i = 0
    while i < len(rows):
        cells = _cells(rows[i])
        # 数据行：首列是纯数字序号
        if cells and re.fullmatch(r"\d{1,2}", cells[0]) and len(cells) >= 3:
            name = cells[1]
            dates = cells[2:]           # 12 个月（可能含 ……）
            # 下一行若不含序号、且首格是时刻，则视为时刻行
            times = []
            if i + 1 < len(rows):
                nxt = _cells(rows[i + 1])
                if nxt and not re.fullmatch(r"\d{1,2}", nxt[0]) and ":" in nxt[0]:
                    times = nxt
                    i += 1
            # 按非空日期顺序对齐时刻
            # 注意：个别单元格塞了两个日期，例如 PMI 3 月列是 "4/三注531/二"
            # 表示「2月数据顺延到3月4日发布」+「3月数据3月31日发布」，
            # 必须拆开，否则会漏事件。
            ti = 0
            for mi, cell in enumerate(dates, start=1):
                if not cell or cell.strip() in ("……", "...", "—", "-"):
                    continue
                for dm in re.finditer(r"(\d{1,2})/([一二三四五六日])", cell):
                    day = int(dm.group(1))
                    t = times[ti] if ti < len(times) else ""
                    ti += 1
                    tm = re.match(r"(\d{1,2})[:：](\d{2})", t.strip())
                    hhmm = f"{int(tm.group(1)):02d}:{tm.group(2)}" if tm else "09:30"
                    events.append((mi, day, hhmm, name))
        i += 1

    return year, events


def load():
    """便捷入口：返回 (year, events)"""
    return parse(fetch_html())


if __name__ == "__main__":
    year, evs = load()
    print(f"年份: {year}  事件数: {len(evs)}")
    seen = {}
    for mo, d, t, n in evs:
        seen.setdefault(n, []).append(f"{mo}/{d} {t}")
    for n, v in seen.items():
        print(f"  {n:36} {len(v):>2} 次  {v[:3]}")