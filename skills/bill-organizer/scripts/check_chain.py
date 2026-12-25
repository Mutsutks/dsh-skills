#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""余额链校验：前一笔余额 ± 本笔金额 = 本笔余额。

用法：
    python check_chain.py <bills.json>

输出每个账户的验算笔数、断点；0 断点才算转录无误。
"""
import json
import sys


def main(path):
    rows = json.load(open(path, encoding="utf-8-sig"))["rows"]
    srcs = sorted({r["src"] for r in rows if r.get("bal") is not None})
    if not srcs:
        print("没有带余额的账户，跳过余额链校验")
        return 0
    total_bad = 0
    for src in srcs:
        rs = [r for r in rows if r["src"] == src
              and r.get("bal") is not None and r.get("amt") is not None]
        if len(rs) < 2:
            print(f"{src}: 不足两笔，跳过")
            continue
        if all(r.get("time") for r in rs):
            rs.sort(key=lambda r: (r["date"], r["time"]))
        else:
            # 没有时间时按「同日余额从高到低」当作时间顺序（支出场景）
            rs.sort(key=lambda r: (r["date"], -r["bal"]))
        breaks, prev = [], None
        for r in rs:
            if prev is not None:
                exp = round(prev["bal"] + r["amt"], 2)
                if abs(exp - r["bal"]) > 0.005:
                    breaks.append((prev, r, exp))
            prev = r
        total_bad += len(breaks)
        print(f"{src}: {len(rs)} 笔，断点 {len(breaks)}")
        for p, c, exp in breaks[:20]:
            print(f"   {c['date']} {str(c.get('merchant', ''))[:30]} "
                  f"金额 {c['amt']} 上一笔余额 {p['bal']} → 期望 {exp}，实际 {c['bal']}")
    print("OK：全部闭合" if total_bad == 0 else f"存在 {total_bad} 个断点，先修数据")
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
