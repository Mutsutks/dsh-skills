# -*- coding: utf-8 -*-
"""消费强度评估（模板）。

用法：
    python eval_intensity.py            # 工资按代发工资自动估计
    python eval_intensity.py 2160       # 指定月工资

口径：全部消费计入（食堂/AA/吃谷都算），只排除押金与账户间调拨；退款已净额冲减；
只用完整月；区分一次性与常态。
"""
import statistics as st
import sys
from datetime import date
from collections import defaultdict

import billing_core as C

# 刚性支出（可按自己的分类改）；其余算弹性
RIGID = {"食堂/校园卡", "交通出行", "通讯网络", "医疗健康", "银行手续费"}


def D(s):
    y, m, d = map(int, s.split("-"))
    return date(y, m, d)


exp = [r for r in C.rows if r["flow"] == "支出"]

# 完整月窗口：去掉开户/首月不满与最后一个月未结束
complete = []
for m in C.MONTHS:
    d0 = D(m + "-01")
    nxt = date(d0.year + (d0.month == 12), d0.month % 12 + 1, 1)
    days = (nxt - d0).days
    e, n = C.month_sum[m]["支出"], C.month_sum[m]["笔数"]
    # 只把“有消费且笔数看起来像整月”的月份放进窗口（按需调整）
    if n >= 10:
        complete.append(m)

sal_rows = [r["amt"] for r in C.rows if r["kind"] == "代发工资"]
salary = float(sys.argv[1]) if len(sys.argv) > 1 else (
    round(sum(sal_rows) / len(sal_rows), 2) if sal_rows else None)

print("=" * 66)
print(f"总净支出 {C.TOTAL_EXP:,.2f}｜退款冲减 {C.TOTAL_REFUND:,.2f}｜收入 {C.TOTAL_INC:,.2f}｜"
      f"支出 {C.TOTAL_CNT} 笔｜调拨 {C.TOTAL_TR:,.2f}")

print("\n【1】按月：绝对水平")
print(f"{'月份':<10}{'净支出':>10}{'天数':>5}{'日均':>8}{'笔数':>6}{'笔均':>8}")
for m in C.MONTHS:
    d0 = D(m + "-01")
    nxt = date(d0.year + (d0.month == 12), d0.month % 12 + 1, 1)
    days = (nxt - d0).days
    e, n = C.month_sum[m]["支出"], C.month_sum[m]["笔数"]
    print(f"{m:<10}{e:>10.2f}{days:>5}{e/days:>8.2f}{n:>6}{e/n if n else 0:>8.2f}")

if complete:
    tot = sum(C.month_sum[m]["支出"] for m in complete)
    n = sum(C.month_sum[m]["笔数"] for m in complete)
    days = sum((date(D(m + '-01').year + (D(m + '-01').month == 12),
                     D(m + '-01').month % 12 + 1, 1) - D(m + '-01')).days for m in complete)
    print(f"\n【2】完整月窗口（{complete}，{days} 天，{n} 笔）")
    print(f"  净支出 {tot:,.2f}  日均 {tot/days:.2f}  月均 {tot/len(complete):,.2f}  笔均 {tot/n:.2f}")

print("\n【3】相对收入")
if salary:
    for m in complete:
        e = C.month_sum[m]["支出"]
        print(f"  {m}: 支出 {e:>8.2f}／工资 {salary:,.0f} = {e/salary:>5.0%}   "
              f"{'超支' if e > salary else '有结余'}")
else:
    print("  （未提供工资；跳过。可在命令行传：python eval_intensity.py <月工资>）")

rig = sum(v["金额"] for k, v in C.cat_sum.items() if k in RIGID)
print(f"\n【4】结构")
print(f"  刚性 {rig:,.2f} = {rig/C.TOTAL_EXP:.1%}   弹性 {C.TOTAL_EXP-rig:,.2f} = {1-rig/C.TOTAL_EXP:.1%}")
for k, v in sorted(C.cat_sum.items(), key=lambda kv: -kv[1]["金额"]):
    print(f"    {k:<26}{v['金额']:>9.2f}  {v['金额']/C.TOTAL_EXP:>5.1%}  {v['笔数']:>3} 笔")

amts = sorted(-r["amt"] for r in exp if r["amt"])
if amts:
    print(f"\n【5】单笔结构（{len(amts)} 笔）")
    print(f"  中位 {st.median(amts):.2f}  均值 {st.mean(amts):.2f}  "
          f"P90 {amts[int(len(amts)*0.9)]:.2f}  最大 {amts[-1]:.2f}")
    for lo, hi, lab in [(0, 5, "≤5"), (5, 20, "5–20"), (20, 50, "20–50"), (50, 100, "50–100"), (100, 9e9, ">100")]:
        sel = [a for a in amts if lo < a <= hi]
        print(f"  {lab:<8}{len(sel):>4} 笔 {len(sel)/len(amts):>5.1%}   金额 {sum(sel):>8.2f} {sum(sel)/C.TOTAL_EXP:>5.1%}")
    top10 = sum(amts[-10:])
    print(f"  最大 10 笔 {top10:,.2f}，占 {top10/C.TOTAL_EXP:.1%}")

if len(complete) >= 2:
    mon = [C.month_sum[m]["支出"] for m in complete]
    print(f"\n【6】波动")
    print(f"  极差 {max(mon)-min(mon):,.2f}，变异系数 {st.pstdev(mon)/st.mean(mon):.1%}")

print(f"\n【7】现金流（有余额的账户）")
for src in sorted({r["src"] for r in C.rows if r.get("bal") is not None}):
    bal = [r for r in C.rows if r["src"] == src and r.get("bal") is not None]
    print(f"  {src}: 余额 <5 元 {sum(1 for r in bal if r['bal']<5)} 次，"
          f"≤2 元 {sum(1 for r in bal if r['bal']<=2)} 次")

wd = [r for r in C.rows if "提现" in r["kind"]]
print(f"  提现类 {len(wd)} 笔共 {sum(r['amt'] for r in wd):,.2f}")

print(f"\n【8】频次")
for kw in ("洗衣", "单车", "地铁"):
    c = sum(1 for r in exp if kw in r["merchant"])
    print(f"  {kw}: {c} 次")

if complete:
    wk = defaultdict(lambda: [0, 0.0])
    for r in exp:
        if r["month"] in complete:
            k = "周末" if D(r["date"]).weekday() >= 5 else "工作日"
            wk[k][0] += 1
            wk[k][1] += -r["amt"]
    print(f"\n【9】工作日 / 周末")
    for k, (c, v) in wk.items():
        dd = sum(1 for i in range(days) if True)  # 简化的天数占位
        print(f"  {k}: {c} 笔 {v:,.2f}")
