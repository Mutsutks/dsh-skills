#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把人名脱敏成「姓氏 + **」。只改 merchant / note / override.note；店名、公司名不受影响。

用法：
    python mask_personal_names.py <bills.json> 张三 李四 ...

会就地写回文件；先自行备份。
"""
import json
import sys


def mask(s, names):
    for n in names:
        if n:
            s = s.replace(n, n[0] + "**")
    return s


def main(path, names):
    data = json.load(open(path, encoding="utf-8-sig"))
    n = 0
    for r in data["rows"]:
        for k in ("merchant", "note"):
            if isinstance(r.get(k), str):
                v = mask(r[k], names)
                if v != r[k]:
                    r[k] = v
                    n += 1
        if isinstance(r.get("override"), dict) and isinstance(r["override"].get("note"), str):
            v = mask(r["override"]["note"], names)
            if v != r["override"]["note"]:
                r["override"]["note"] = v
                n += 1
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    blob = json.dumps(data["rows"], ensure_ascii=False)
    left = [x for x in names if x and x in blob]
    print(f"脱敏 {n} 处；残留全名：{left or '无'}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法：python mask_personal_names.py <bills.json> 张三 李四 ...")
        sys.exit(2)
    main(sys.argv[1], sys.argv[2:])
