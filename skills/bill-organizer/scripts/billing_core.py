# -*- coding: utf-8 -*-
"""账单数据核心（模板）：读取逐笔 → 分类 → 余额链校验 → 汇总。

使用前请改：
  1. `classify()` / `_cat_by_merchant()` 里的商户关键词与归类 —— 换成你账单里的真实商户
  2. `CAT_ORDER` —— 你的用途分类
其余（flow/impact 口径、余额链、按月×用途聚合、明细合并）可直接用。

同目录需要：bills.json（必需）；app_totals.json（可选，用于对账）。
"""
import json
import os
from collections import defaultdict, OrderedDict

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)


def _load(name):
    p = os.path.join(BASE, name)
    if not os.path.exists(p):
        return None
    return json.load(open(p, encoding="utf-8-sig"))


_bills = _load("bills.json")
rows = _bills["rows"] if isinstance(_bills, dict) else (_bills or [])
app_totals = _load("app_totals.json") or []

# ---------------------------------------------------------------- 分类（请按自己的账单改）
CAT_ORDER = [
    "餐饮美食", "食堂/校园卡", "交通出行", "购物（日用/服饰/数码）",
    "生活服务（洗衣/理发/充电）", "数码维修", "通讯网络", "医疗健康",
    "娱乐（游戏/演出/展）", "AI 订阅", "学习与订阅", "银行手续费",
    "转账与人情", "其他（待确认）",
]
INCOME = "收入"
TRANSFER = "资金调拨（不计收支）"

FOOD_KW = ["便利店", "咖啡", "奶茶", "餐饮", "餐厅", "饭店", "食品", "面包", "快餐", "外卖"]
TRANSPORT_KW = ["地铁", "公交", "单车", "铁路", "火车", "打车", "网约车"]
SHOP_KW = ["淘宝", "天猫", "京东", "拼多多", "超市", "百货", "服饰"]


def _cat_by_merchant(m):
    """按商户名/摘要判断用途；返回用途或 None。改这里的关键词即可。"""
    m = m or ""
    if any(k in m for k in ("校园卡", "一卡通", "大学", "学校")):
        return "食堂/校园卡"
    if any(k in m for k in TRANSPORT_KW):
        return "交通出行"
    if any(k in m for k in ("洗衣", "理发", "充电宝")):
        return "生活服务（洗衣/理发/充电）"
    if any(k in m for k in ("维修", "换屏")):
        return "数码维修"
    if any(k in m for k in ("医院", "药店")):
        return "医疗健康"
    if any(k in m for k in ("游戏", "Steam", "Valve", "演出", "漫展", "门票", "影城", "影院", "电影")):
        return "娱乐（游戏/演出/展）"
    if any(k in m.lower() for k in ("deepseek", "gemini", "chatgpt", "claude", "openai")):
        return "AI 订阅"
    if any(k in m for k in ("打印", "文具")):
        return "学习与订阅"
    if any(k in m for k in ("话费", "电信", "移动", "联通", "运营商")):
        return "通讯网络"
    if any(k in m for k in FOOD_KW):
        return "餐饮美食"
    if any(k in m for k in SHOP_KW):
        return "购物（日用/服饰/数码）"
    if any(k in m for k in ("扫二维码", "转账")):
        return "转账与人情"
    return None


def classify(r):
    """返回 (用途, 备注)。用户确认过的改判走 r['override']，在下面循环里优先。"""
    kind, m, amt = r["kind"], r["merchant"], r["amt"] or 0

    # ---- 资金调拨（不算消费，也不算收入）
    if kind in ("微信零钱提现", "转账给自己", "网上快捷提现", "开户"):
        return TRANSFER, ""
    if "理财" in kind or "朝朝宝" in kind:
        return TRANSFER, "理财申购"
    if "数字人民币" in kind:
        return TRANSFER, ""
    if kind == "押金":
        return TRANSFER, "押金（扣款）"
    if kind == "押金退回":
        return TRANSFER, "押金退回"

    # ---- 收入
    if kind == "利息":
        return INCOME, ""
    if kind == "代发工资":
        return INCOME, ""
    if kind == "报销":
        return INCOME, ""
    if kind == "支付鼓励金":
        return INCOME, ""
    if kind == "信使费":
        return "银行手续费", ""

    # ---- 退款：尽量挂回原用途（净额法）
    if kind == "退款":
        return (_cat_by_merchant(m) or "其他（待确认）"), "退款冲减原用途"

    # ---- 支出
    cat = _cat_by_merchant(m)
    if cat:
        return cat, ""
    return "其他（待确认）", "未能识别商户，请补充规则"


for r in rows:
    if r.get("override"):
        cat, note = r["override"]["cat"], r["override"]["note"]
    else:
        cat, note = classify(r)
    r["cat"] = cat
    if note:
        r["note"] = (r["note"] + "；" + note) if r.get("note") else note
    r["month"] = r.get("month") or r["date"][:7]
    if r["amt"] is None or cat == TRANSFER:
        r["flow"] = "调拨"
    elif r["kind"] == "退款":
        r["flow"] = "退款"
    elif r["amt"] > 0:
        r["flow"] = "收入"
    else:
        r["flow"] = "支出"
    r["impact"] = -r["amt"] if r["flow"] in ("支出", "退款") and r["amt"] is not None else 0.0


# ---------------------------------------------------------------- 余额链校验
def check_chain(src):
    rs = [r for r in rows if r["src"] == src and r.get("bal") is not None and r.get("amt") is not None]
    if len(rs) < 2:
        return [], 0
    if all(r.get("time") for r in rs):
        rs.sort(key=lambda r: (r["date"], r["time"]))
    else:
        rs.sort(key=lambda r: (r["date"], -r["bal"]))
    breaks, prev = [], None
    for r in rs:
        if prev is not None:
            exp = round(prev["bal"] + r["amt"], 2)
            if abs(exp - r["bal"]) > 0.005:
                breaks.append((r["date"], r["merchant"], r["amt"], prev["bal"], r["bal"], exp))
        prev = r
    return breaks, len(rs)


ACCOUNTS = sorted({r["src"] for r in rows})
CHAIN_ACCOUNTS = sorted({r["src"] for r in rows if r.get("bal") is not None})
SPARSE = {}          # 可选：{账户: "为什么不验算"}，只截到零星行的账户
MONTH_NOTE = {}      # 可选：{月份: "本月说明"}

chain_report = OrderedDict((s, check_chain(s)) for s in CHAIN_ACCOUNTS)

MONTHS = sorted({r["month"] for r in rows})


def _new_cat():
    return {"金额": 0.0, "笔数": 0, "退款笔数": 0, "月份": set(), "笔": [], "退款": 0.0}


month_sum = OrderedDict((m, {"支出": 0.0, "退款": 0.0, "收入": 0.0, "调拨": 0.0,
                            "笔数": 0, "退款笔数": 0, "收入笔数": 0}) for m in MONTHS)
cat_sum = OrderedDict()
pivot = defaultdict(lambda: defaultdict(float))

for r in rows:
    d = month_sum[r["month"]]
    if r["flow"] in ("支出", "退款"):
        d["支出"] += r["impact"]
        e = cat_sum.setdefault(r["cat"], _new_cat())
        e["金额"] += r["impact"]
        e["月份"].add(r["month"])
        pivot[r["cat"]][r["month"]] += r["impact"]
        if r["flow"] == "退款":
            d["退款"] += r["amt"]
            d["退款笔数"] += 1
            e["退款笔数"] += 1
            e["退款"] += r["amt"]
        else:
            d["笔数"] += 1
            e["笔数"] += 1
            e["笔"].append(-r["amt"])
    elif r["flow"] == "收入":
        d["收入"] += r["amt"]
        d["收入笔数"] += 1
    else:
        d["调拨"] += (r["amt"] or 0)

TOTAL_EXP = round(sum(v["金额"] for v in cat_sum.values()), 2)
TOTAL_REFUND = round(sum(v["退款"] for v in cat_sum.values()), 2)
TOTAL_INC = round(sum(v["收入"] for v in month_sum.values()), 2)
TOTAL_CNT = sum(v["笔数"] for v in month_sum.values())
TOTAL_RCNT = sum(v["退款笔数"] for v in month_sum.values())
TOTAL_TR = round(sum(v["调拨"] for v in month_sum.values()), 2)

by_kind_inc = OrderedDict()
by_kind_tr = OrderedDict()
for r in rows:
    if r["flow"] == "收入":
        e = by_kind_inc.setdefault(r["kind"], {"金额": 0.0, "笔数": 0, "说明": set()})
        e["金额"] += r["amt"]
        e["笔数"] += 1
        e["说明"].add(r.get("note", ""))
    elif r["flow"] == "调拨":
        e = by_kind_tr.setdefault(r["kind"], {"金额": 0.0, "笔数": 0, "说明": set(), "未知": 0})
        e["金额"] += (r["amt"] or 0)
        e["笔数"] += 1
        e["说明"].add(r.get("note", ""))
        if r["amt"] is None:
            e["未知"] += 1


def merged(month, cat):
    """某月某用途：支出与退款净额合并成一行。"""
    rs = [r for r in rows if r["month"] == month and r["cat"] == cat
          and r["flow"] in ("支出", "退款")]
    if not rs:
        return None
    out = [r for r in rs if r["flow"] == "支出"]
    ref = [r for r in rs if r["flow"] == "退款"]
    agg = OrderedDict()
    for r in out:
        key = r["merchant"]
        a = agg.setdefault(key, [0, 0.0])
        a[0] += 1
        a[1] += -r["amt"]
    parts = [f"{k}×{v[0]}" if v[0] > 1 else k
             for k, v in sorted(agg.items(), key=lambda kv: -kv[1][1])]
    net = sum(r["impact"] for r in rs)
    dates = sorted(r["date"] for r in rs if r["date"])
    span = (dates[0] if dates[0] == dates[-1] else f"{dates[0]} ~ {dates[-1]}") if dates else ""
    notes = []
    for r in rs:
        n = r.get("note", "")
        if n and n not in notes:
            notes.append(n)
    notes.sort(key=len, reverse=True)
    kept = [n for n in notes if not any(n != k and n in k for k in notes)]
    if ref:
        kept.insert(0, f"含退款 {len(ref)} 笔共 {sum(r['amt'] for r in ref):.2f} 元，已冲减")
    note = "；".join(dict.fromkeys(kept))
    if len(note) > 78:
        note = note[:76] + "…"
    return {"cat": cat, "cnt": len(out), "rcnt": len(ref), "amt": round(net, 2),
            "refund": round(sum(r["amt"] for r in ref), 2),
            "merchants": "、".join(parts) or "（本月只有退款）", "span": span, "note": note}


if __name__ == "__main__":
    print(f"行数 {len(rows)}  净支出 {TOTAL_EXP:,.2f}  退款冲减 {TOTAL_REFUND:,.2f}  "
          f"收入 {TOTAL_INC:,.2f}  支出笔数 {TOTAL_CNT}  退款笔数 {TOTAL_RCNT}  调拨 {TOTAL_TR:,.2f}")
    for m, d in month_sum.items():
        print(f"  {m}: 净支出 {d['支出']:>8.2f} 退款 {d['退款']:>7.2f} 收入 {d['收入']:>9.2f} "
              f"调拨 {d['调拨']:>9.2f} 笔数 {d['笔数']}")
    print("分类:", ", ".join(f"{k} {v['金额']:.2f}" for k, v in
                          sorted(cat_sum.items(), key=lambda kv: -kv[1]["金额"])))
