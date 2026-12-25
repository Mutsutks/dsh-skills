# -*- coding: utf-8 -*-
"""把 bills.json 汇总成 6 个工作表的 Excel（模板）。

用法：把 bills.json（和可选的 app_totals.json）放在同一目录，然后
    python build_report.py
输出：<上一级目录>/账单整理_按月按用途.xlsx

可以先改：RULES（分类规则文案）、CAT_ORDER（在 billing_core.py 里）。
"""
import os
from collections import OrderedDict, defaultdict

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

import billing_core as C

# 分类规则文案（按你的账单改写；留空则显示“—”）
RULES = {
    # "餐饮美食": "外卖、餐馆、便利店、食品店",
    # "食堂/校园卡": "校园卡充值（食堂/洗浴/校内超市）",
    # "AI 订阅": "DeepSeek / Gemini 等 AI 服务",
}

wb = Workbook()

H_FILL = PatternFill("solid", fgColor="1F3864")
H_FONT = Font(color="FFFFFF", bold=True, size=10)
SEC_FILL = PatternFill("solid", fgColor="DDEBF7")
TOT_FILL = PatternFill("solid", fgColor="FFF2CC")
INC_FILL = PatternFill("solid", fgColor="E2EFDA")
TR_FILL = PatternFill("solid", fgColor="F2F2F2")
WARN_FILL = PatternFill("solid", fgColor="FCE4D6")
THIN = Side(style="thin", color="BFBFBF")
MED = Side(style="medium", color="1F3864")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
MONEY = "#,##0.00"
PCT = "0.0%"


def sec(ws, row, text, span=8):
    c = ws.cell(row=row, column=1, value=text)
    c.font = Font(bold=True, size=12, color="1F3864")
    for i in range(1, span + 1):
        ws.cell(row=row, column=i).fill = SEC_FILL
    ws.row_dimensions[row].height = 22


def head(ws, row, headers):
    for i, h in enumerate(headers, 1):
        c = ws.cell(row=row, column=i, value=h)
        c.fill, c.font, c.border = H_FILL, H_FONT, BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 28


def put(ws, row, values, fmts=None, fill=None, bold=False, top_med=False, color=None):
    fmts = fmts or {}
    for i, v in enumerate(values, 1):
        c = ws.cell(row=row, column=i, value=v)
        c.border = BORDER
        if i in fmts:
            c.number_format = fmts[i]
        if fill:
            c.fill = fill
        if bold:
            c.font = Font(bold=True, color=color or "000000")
        elif color:
            c.font = Font(color=color)
        c.alignment = Alignment(vertical="center",
                                wrap_text=(i in fmts or isinstance(v, str) and len(str(v)) > 24))
        if top_med:
            c.border = Border(left=THIN, right=THIN, bottom=THIN, top=MED)


# ================================================================= 1. 总览
ws = wb.active
ws.title = "总览·总计"
ws["A1"] = "账单总览"
ws["A1"].font = Font(bold=True, size=16, color="1F3864")
ws["A2"] = (f"数据来源：{len(C.rows)} 笔原始记录，账户：{' / '.join(C.ACCOUNTS)}。"
            f"退款已按净额冲减对应支出。")
ws["A2"].font = Font(size=9, color="808080")

r = 4
sec(ws, r, "一、每月总计", 9)
r += 1
head(ws, r, ["月份", "净支出（已冲减退款）", "其中退款冲减", "收入合计", "净额（收入−支出）",
             "支出笔数", "笔均", "占全期支出", "本月说明"])
r += 1
for m, d in C.month_sum.items():
    put(ws, r, [m, round(d["支出"], 2), round(d["退款"], 2) or None, round(d["收入"], 2),
                round(d["收入"] - d["支出"], 2),
                d["笔数"], round(d["支出"] / d["笔数"], 2) if d["笔数"] else 0,
                d["支出"] / C.TOTAL_EXP if C.TOTAL_EXP else 0, C.MONTH_NOTE.get(m, "")],
        fmts={2: MONEY, 3: MONEY, 4: MONEY, 5: MONEY, 7: MONEY, 8: PCT})
    r += 1
put(ws, r, ["合计", C.TOTAL_EXP, C.TOTAL_REFUND, C.TOTAL_INC,
            round(C.TOTAL_INC - C.TOTAL_EXP, 2),
            C.TOTAL_CNT, round(C.TOTAL_EXP / C.TOTAL_CNT, 2) if C.TOTAL_CNT else 0, 1.0, ""],
    fmts={2: MONEY, 3: MONEY, 4: MONEY, 5: MONEY, 7: MONEY, 8: PCT},
    fill=TOT_FILL, bold=True, top_med=True)
month_total_row = r
r += 2

sec(ws, r, "二、各用途总计（支出，已冲减退款）", 9)
r += 1
head(ws, r, ["用途", "净金额", "占全期支出", "笔数", "其中退款", "笔均", "最大单笔", "出现月份", "月均"])
r += 1
for cat in sorted(C.cat_sum, key=lambda c: -C.cat_sum[c]["金额"]):
    e = C.cat_sum[cat]
    put(ws, r, [cat, round(e["金额"], 2), e["金额"] / C.TOTAL_EXP if C.TOTAL_EXP else 0, e["笔数"],
                round(e["退款"], 2) or None,
                round(e["金额"] / e["笔数"], 2) if e["笔数"] else None,
                round(max(e["笔"]), 2) if e["笔"] else None,
                f"{len(e['月份'])} 个月", round(e["金额"] / len(e["月份"]), 2)],
        fmts={2: MONEY, 3: PCT, 5: MONEY, 6: MONEY, 7: MONEY, 9: MONEY})
    r += 1
put(ws, r, ["合计", C.TOTAL_EXP, 1.0, C.TOTAL_CNT, C.TOTAL_REFUND,
            round(C.TOTAL_EXP / C.TOTAL_CNT, 2) if C.TOTAL_CNT else None,
            round(max((max(v["笔"]) for v in C.cat_sum.values() if v["笔"]), default=0), 2),
            f"{len(C.MONTHS)} 个月", round(C.TOTAL_EXP / len(C.MONTHS), 2) if C.MONTHS else None],
    fmts={2: MONEY, 3: PCT, 5: MONEY, 6: MONEY, 7: MONEY, 9: MONEY},
    fill=TOT_FILL, bold=True, top_med=True)
cat_total_row = r
r += 2

sec(ws, r, "三、用途 × 月份 交叉表（净额，已冲减退款）", 9)
r += 1
head(ws, r, ["用途"] + C.MONTHS + ["合计", "占比", "笔数"])
r += 1
for cat in sorted(C.cat_sum, key=lambda c: -C.cat_sum[c]["金额"]):
    vals = [round(C.pivot[cat].get(m, 0.0), 2) if C.pivot[cat].get(m) else None for m in C.MONTHS]
    put(ws, r, [cat] + vals + [round(C.cat_sum[cat]["金额"], 2),
                               C.cat_sum[cat]["金额"] / C.TOTAL_EXP if C.TOTAL_EXP else 0,
                               C.cat_sum[cat]["笔数"]],
        fmts={i: MONEY for i in range(2, 2 + len(C.MONTHS))} |
             {2 + len(C.MONTHS): MONEY, 3 + len(C.MONTHS): PCT})
    r += 1
put(ws, r, ["合计"] +
    [round(sum(C.pivot[c].get(m, 0.0) for c in C.cat_sum), 2) for m in C.MONTHS] +
    [C.TOTAL_EXP, 1.0, C.TOTAL_CNT],
    fmts={i: MONEY for i in range(2, 2 + len(C.MONTHS))} |
         {2 + len(C.MONTHS): MONEY, 3 + len(C.MONTHS): PCT},
    fill=TOT_FILL, bold=True, top_med=True)
r += 2

sec(ws, r, "四、收入与资金调拨（不计入支出）", 9)
r += 1
head(ws, r, ["类型", "项目", "金额", "笔数", "说明"])
r += 1
for kind, e in C.by_kind_inc.items():
    put(ws, r, ["收入", kind, round(e["金额"], 2), e["笔数"],
                "；".join(sorted(x for x in e["说明"] if x))[:70]],
        fmts={3: MONEY}, fill=INC_FILL)
    r += 1
put(ws, r, ["收入小计", "", C.TOTAL_INC, sum(e["笔数"] for e in C.by_kind_inc.values()), ""],
    fmts={3: MONEY}, fill=TOT_FILL, bold=True, top_med=True)
r += 1
for kind, e in C.by_kind_tr.items():
    amt = None if e.get("未知") == e["笔数"] else round(e["金额"], 2)
    put(ws, r, ["资金调拨", kind, amt, e["笔数"],
                "；".join(sorted(x for x in e["说明"] if x))[:70]],
        fmts={3: MONEY}, fill=TR_FILL)
    r += 1
put(ws, r, ["调拨小计", "", C.TOTAL_TR, sum(e["笔数"] for e in C.by_kind_tr.values()),
            "钱只是换口袋，不进收支"],
    fmts={3: MONEY}, fill=TR_FILL, bold=True, top_med=True)

r += 1
ws.cell(row=r, column=1, value="怎么读这张表").font = Font(bold=True, color="C00000")
food_cats = [k for k in ("食堂/校园卡", "餐饮美食") if k in C.cat_sum]
food = sum(C.cat_sum[k]["金额"] for k in food_cats)
for t in [
    f"1. 退款 {C.TOTAL_REFUND:,.2f} 元已按「冲减原用途」处理（净额法），不当作收入；支出栏已是净额。",
    f"2. 收入 {C.TOTAL_INC:,.2f} 的构成见上表；「资金调拨」是账户间搬钱（提现/自转账/理财/押金），不算收支。",
    f"3. 吃（{' + '.join(food_cats)}）合计 {food:,.2f} 元，占 {food / C.TOTAL_EXP:.1%}；"
    "食堂/校园卡与 AA 都属于消费，不剔除。",
    "4. 分类按商户性质重判，不是 App 原分类；改判对照见「分类规则」表。",
    "5. 缺行、缺月在「核对与缺口」逐格列出；余额链验算也在这张表里。",
]:
    c = ws.cell(row=r + 1, column=1, value=t)
    c.font = Font(size=9)
    ws.merge_cells(start_row=r + 1, start_column=1, end_row=r + 1, end_column=9)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[r + 1].height = 32
    r += 1

for col, w in {"A": 26, "B": 17, "C": 14, "D": 15, "E": 15, "F": 11, "G": 11,
               "H": 13, "I": 42}.items():
    ws.column_dimensions[col].width = w

# ================================================================= 2. 明细（合并）
ws2 = wb.create_sheet("明细（按月·按用途）")
ws2["A1"] = "明细：同一类型多笔合并成一行"
ws2["A1"].font = Font(bold=True, size=16, color="1F3864")
ws2["A2"] = ("一行 = 某个月的一个用途，金额是「支出 − 退款」的净额。"
             "逐笔流水看最后一张「附·逐笔原始」。")
ws2["A2"].font = Font(size=9, color="808080")

r = 4
head(ws2, r, ["月份", "用途 / 类型", "笔数", "其中退款", "金额（净）", "占本月支出",
              "时间范围", "商户构成（笔数）", "备注"])
r += 1
grand_rows = []
for m in C.MONTHS:
    d = C.month_sum[m]
    groups = [C.merged(m, c) for c in C.CAT_ORDER]
    groups = [g for g in groups if g]
    groups.sort(key=lambda g: -g["amt"])
    for g in groups:
        put(ws2, r, [m, g["cat"], g["cnt"], round(g["refund"], 2) or None, g["amt"],
                     g["amt"] / d["支出"] if d["支出"] else None, g["span"], g["merchants"], g["note"]],
            fmts={4: MONEY, 5: MONEY, 6: PCT})
        r += 1
    put(ws2, r, [m, "本月支出合计（净）", d["笔数"], round(d["退款"], 2) or None,
                 round(d["支出"], 2), 1.0, "", "", ""],
        fmts={4: MONEY, 5: MONEY, 6: PCT}, fill=TOT_FILL, bold=True, top_med=True)
    grand_rows.append(r)
    r += 1

    def grouped(flow, kinds):
        for kind in kinds:
            rs = [x for x in C.rows if x["month"] == m and x["flow"] == flow and x["kind"] == kind]
            if not rs:
                continue
            ds = sorted(x["date"] for x in rs if x["date"])
            span = (ds[0] if ds[0] == ds[-1] else f"{ds[0]} ~ {ds[-1]}") if ds else ""
            agg = OrderedDict()
            for x in rs:
                a = agg.setdefault(x["merchant"], [0, 0.0])
                a[0] += 1
                a[1] += (x["amt"] or 0)
            parts = [f"{k}×{v[0]}" if v[0] > 1 else k
                     for k, v in sorted(agg.items(), key=lambda kv: -kv[1][1])]
            yield kind, rs, span, "、".join(parts)

    inc = OrderedDict()
    for row in C.rows:
        if row["month"] == m and row["flow"] == "收入":
            e = inc.setdefault(row["kind"], [0, 0.0])
            e[0] += 1
            e[1] += row["amt"]
    for kind, rs, span, merch in grouped("收入", inc.keys()):
        put(ws2, r, [m, f"收入·{kind}", len(rs), None, round(sum(x["amt"] for x in rs), 2),
                     None, span, merch, "计入收入"],
            fmts={5: MONEY}, fill=INC_FILL)
        r += 1
    if inc:
        put(ws2, r, [m, "本月收入合计", sum(e[0] for e in inc.values()), None,
                     round(sum(e[1] for e in inc.values()), 2), None, "", "", ""],
            fmts={5: MONEY}, fill=TOT_FILL, bold=True)
        r += 1

    tr = OrderedDict()
    for row in C.rows:
        if row["month"] == m and row["flow"] == "调拨":
            e = tr.setdefault(row["kind"], [0, 0.0])
            e[0] += 1
            e[1] += (row["amt"] or 0)
    for kind, rs, span, merch in grouped("调拨", tr.keys()):
        unk = sum(1 for x in rs if x["amt"] is None)
        amt = None if unk == len(rs) else round(sum((x["amt"] or 0) for x in rs), 2)
        put(ws2, r, [m, f"资金调拨·{kind}", len(rs), None, amt, None, span, merch,
                     "不计入支出；金额被遮挡" if unk else "不计入支出（换口袋/会退回）"],
            fmts={5: MONEY}, fill=TR_FILL)
        r += 1
    r += 1

put(ws2, r, ["全期", "全期支出合计（净）", C.TOTAL_CNT, C.TOTAL_REFUND, C.TOTAL_EXP, 1.0, "",
             f"共 {len(C.rows)} 笔原始记录", f"收入合计 {C.TOTAL_INC:,.2f}"],
    fmts={4: MONEY, 5: MONEY, 6: PCT}, fill=TOT_FILL, bold=True, top_med=True)
for col, w in {"A": 11, "B": 26, "C": 7, "D": 11, "E": 13, "F": 11,
               "G": 23, "H": 58, "I": 52}.items():
    ws2.column_dimensions[col].width = w
ws2.freeze_panes = "A5"

# ================================================================= 3. 分类规则
ws4 = wb.create_sheet("分类规则")
ws4["A1"] = "分类规则"
ws4["A1"].font = Font(bold=True, size=16, color="1F3864")
head(ws4, 3, ["用途", "金额", "判定依据"])
r = 4
for cat in sorted(C.cat_sum, key=lambda c: -C.cat_sum[c]["金额"]):
    ws4.cell(row=r, column=1, value=cat).font = Font(bold=True)
    c = ws4.cell(row=r, column=2, value=round(C.cat_sum[cat]["金额"], 2))
    c.number_format = MONEY
    ws4.cell(row=r, column=3, value=RULES.get(cat, "（请在 build_report.py 的 RULES 里补充）"))
    for cc in range(1, 4):
        ws4.cell(row=r, column=cc).border = BORDER
        ws4.cell(row=r, column=cc).alignment = Alignment(wrap_text=True, vertical="top")
    ws4.row_dimensions[r].height = 36
    r += 1

r += 1
ws4.cell(row=r, column=1, value="退款一律用「净额法」：不当作收入，而是冲减原来那笔支出。").font = Font(
    bold=True, color="C00000", size=10)
r += 2

ws4.cell(row=r, column=1, value="App 原分类 → 本次归类 对照（自动生成）").font = Font(bold=True, color="C00000")
r += 1
head(ws4, r, ["App 原分类", "本次归类", "笔数", "金额", "退款"])
r += 1
pairs = defaultdict(lambda: [0, 0.0, 0.0])
for row in C.rows:
    ac = row.get("appcat") or ""
    if not ac or row["flow"] not in ("支出", "退款"):
        continue
    p = pairs[(ac, row["cat"])]
    p[0] += 1
    p[1] += row["impact"]
    p[2] += row["amt"] if row["flow"] == "退款" else 0
for (ac, cat), (n, amt, ref) in sorted(pairs.items(), key=lambda kv: -kv[1][1]):
    put(ws4, r, [ac, cat, n, round(amt, 2), round(ref, 2) or None], fmts={4: MONEY, 5: MONEY})
    r += 1
if not pairs:
    ws4.cell(row=r, column=1, value="（没有带 appcat 的行）")
for col, w in {"A": 24, "B": 28, "C": 30, "D": 14, "E": 12}.items():
    ws4.column_dimensions[col].width = w

# ================================================================= 4. 核对与缺口
ws5 = wb.create_sheet("核对与缺口")
ws5["A1"] = "核对：截图可见金额 vs App 原口径"
ws5["A1"].font = Font(bold=True, size=16, color="1F3864")
ws5["A2"] = "分类页抬头「共 N 笔 / ¥X」与我读到的行逐格对比；差额就是没截到的部分。"
ws5["A2"].font = Font(size=9, color="808080")
r = 4
if C.app_totals:
    head(ws5, r, ["月份", "App 分类", "App 笔数", "App 金额", "我读到笔数", "我读到金额", "差额", "状态"])
    r += 1
    seen = defaultdict(lambda: [0, 0.0])
    for row in C.rows:
        ac = row.get("appcat") or ""
        k = (row["month"], ac)
        seen[k][0] += 1
        seen[k][1] += -(row["amt"] or 0)
    miss_total = 0.0
    for t in C.app_totals:
        k = (t["month"], t["appcat"])
        sn, sa = seen.get(k, [0, 0.0])
        diff = round(t["total"] - sa, 2)
        full = (sn == t["count"]) and abs(diff) < 0.005
        if not full:
            miss_total += diff
        put(ws5, r, [t["month"], t["appcat"], t["count"], t["total"], sn, round(sa, 2), diff,
                     "完整" if full else "缺行（截图截断）"],
            fmts={4: MONEY, 6: MONEY, 7: MONEY}, fill=(None if full else WARN_FILL))
        if not full:
            ws5.cell(row=r, column=8).font = Font(color="C00000", bold=True)
        r += 1
    put(ws5, r, ["合计差额", "", "", "", "", "", round(miss_total, 2), "这部分没进任何汇总"],
        fmts={7: MONEY}, fill=TOT_FILL, bold=True, top_med=True)
    r += 2
else:
    ws5.cell(row=r, column=1, value="未提供 app_totals.json，跳过 App 合计对账。")
    r += 2

ws5.cell(row=r, column=1, value="余额链验算（防抄错数字）").font = Font(bold=True, size=12, color="1F3864")
r += 1
head(ws5, r, ["账户", "参与验算笔数", "断点", "结论"])
r += 1
for src, (breaks, nrow) in C.chain_report.items():
    put(ws5, r, [src, nrow, len(breaks),
                 "逐笔余额衔接全部闭合（前一笔余额 ± 本笔金额 = 本笔余额），无抄错" if not breaks
                 else "；".join(f"{b[0]} {b[1]} {b[2]}" for b in breaks[:5])])
    ws5.cell(row=r, column=4).alignment = Alignment(wrap_text=True, vertical="top")
    r += 1
for src, msg in C.SPARSE.items():
    put(ws5, r, [src, "-", "-", msg], fill=WARN_FILL)
    ws5.cell(row=r, column=4).alignment = Alignment(wrap_text=True, vertical="top")
    ws5.row_dimensions[r].height = 34
    r += 1
if not C.chain_report and not C.SPARSE:
    put(ws5, r, ["（没有带余额的行）", "", "", ""])
    r += 1

r += 1
ws5.cell(row=r, column=1, value="各账户收录范围").font = Font(bold=True, size=12, color="1F3864")
r += 1
for src in C.ACCOUNTS:
    rs = [x for x in C.rows if x["src"] == src and x["date"]]
    ds = sorted(x["date"] for x in rs)
    txt = (f"{len(rs)} 笔，{ds[0]} ~ {ds[-1]}" if ds else "无日期记录")
    ws5.cell(row=r, column=1, value=src).font = Font(bold=True)
    c = ws5.cell(row=r, column=2, value=txt)
    ws5.merge_cells(start_row=r, start_column=2, end_row=r, end_column=8)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    r += 1
for col, w in {"A": 22, "B": 20, "C": 11, "D": 14, "E": 12, "F": 13, "G": 11, "H": 20}.items():
    ws5.column_dimensions[col].width = w

# ================================================================= 5. 附：逐笔原始
ws6 = wb.create_sheet("附·逐笔原始")
ws6["A1"] = f"附：逐笔原始记录（{len(C.rows)} 笔，供核对）"
ws6["A1"].font = Font(bold=True, size=14, color="1F3864")
head(ws6, 2, ["序号", "日期", "月份", "时间", "账户", "交易类型", "商户/摘要", "收支", "金额",
              "用途分类", "App原分类", "备注"])
srt = sorted(C.rows, key=lambda x: (x["date"], x["time"] or "", x["src"]))
r = 3
for i, row in enumerate(srt, 1):
    put(ws6, r, [i, row["date"], row["month"], row["time"], row["src"], row["kind"],
                 row["merchant"], row["flow"], row["amt"], row["cat"],
                 row.get("appcat", ""), row.get("note", "")],
        fmts={9: MONEY})
    if row["flow"] == "收入":
        ws6.cell(row=r, column=9).font = Font(color="C00000")
    elif row["flow"] == "调拨":
        ws6.cell(row=r, column=9).font = Font(color="808080")
        for c in (6, 8):
            ws6.cell(row=r, column=c).fill = TR_FILL
    r += 1
for col, w in {"A": 6, "B": 11, "C": 9, "D": 9, "E": 11, "F": 13, "G": 44,
               "H": 7, "I": 11, "J": 24, "K": 12, "L": 54}.items():
    ws6.column_dimensions[col].width = w
ws6.freeze_panes = "A3"
ws6.auto_filter.ref = f"A2:L{r-1}"

# ================================================================= 6. 图表
ws7 = wb.create_sheet("图表")
ws7["A1"] = "图：用途构成 与 月度趋势"
ws7["A1"].font = Font(bold=True, size=14, color="1F3864")
ws7["A3"] = "用途"
ws7["B3"] = "金额"
rr = 4
for cat in sorted(C.cat_sum, key=lambda c: -C.cat_sum[c]["金额"]):
    ws7.cell(row=rr, column=1, value=cat)
    ws7.cell(row=rr, column=2, value=round(C.cat_sum[cat]["金额"], 2)).number_format = MONEY
    rr += 1
ws7.cell(row=rr, column=1, value="月份")
ws7.cell(row=rr, column=2, value="支出")
rr2 = rr + 1
for m in C.MONTHS:
    ws7.cell(row=rr2, column=1, value=m)
    ws7.cell(row=rr2, column=2, value=round(C.month_sum[m]["支出"], 2)).number_format = MONEY
    rr2 += 1

if rr > 4:
    ch = BarChart()
    ch.type = "bar"
    ch.title = "各用途支出合计（元）"
    ch.style = 10
    ch.add_data(Reference(ws7, min_col=2, min_row=3, max_row=rr - 1), titles_from_data=True)
    ch.set_categories(Reference(ws7, min_col=1, min_row=4, max_row=rr - 1))
    ch.legend = None
    ch.height, ch.width = 11, 16
    ws7.add_chart(ch, "D3")

if rr2 > rr + 1:
    ch2 = LineChart()
    ch2.title = "每月支出（元）"
    ch2.style = 12
    ch2.add_data(Reference(ws7, min_col=2, min_row=rr, max_row=rr2 - 1), titles_from_data=True)
    ch2.set_categories(Reference(ws7, min_col=1, min_row=rr + 1, max_row=rr2 - 1))
    ch2.height, ch2.width = 9, 16
    ws7.add_chart(ch2, "D26")
ws7.column_dimensions["A"].width = 26
ws7.column_dimensions["B"].width = 12

# ================================================================= 保存
out = os.path.join(C.ROOT, "账单整理_按月按用途.xlsx")
wb.save(out)

# ================================================================= 自检
from openpyxl import load_workbook
wb2 = load_workbook(out)
print("=== 自检 ===")
print("工作表:", wb2.sheetnames)
s = wb2["总览·总计"]
mt = s.cell(row=month_total_row, column=2).value
print(f"月总计合计 {mt:.2f} vs {C.TOTAL_EXP:.2f} -> {'OK' if abs(mt - C.TOTAL_EXP) < 0.005 else 'BAD'}")
ct = s.cell(row=cat_total_row, column=2).value
print(f"用途总计合计 {ct:.2f} -> {'OK' if abs(ct - C.TOTAL_EXP) < 0.005 else 'BAD'}")
d = wb2["明细（按月·按用途）"]
month_totals = [d.cell(row=i, column=5).value for i in grand_rows]
print("明细里的月合计:", [f"{x:,.2f}" for x in month_totals],
      "->", "OK" if abs(sum(month_totals) - C.TOTAL_EXP) < 0.005 else "BAD")
print("退款合计:", C.TOTAL_REFUND, " 收入合计:", C.TOTAL_INC, " 调拨:", C.TOTAL_TR)
print("附录行数:", wb2["附·逐笔原始"].max_row - 2)
