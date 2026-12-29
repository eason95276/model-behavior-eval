"""用两个匿名聚合表复算评测开销和判据差异。仅依赖 Python 标准库。"""
import csv
from decimal import Decimal
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED = dict(pressure=2700, memory=750, demo=210, ceval=30,
                math_500=50, aime26=10, live_code_bench=10, ifbench=30)
LONG = tuple("long_" + letter for letter in "ABCD")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def integer(s):
    require(s and s.isascii() and s.isdigit(), "数值必须是非负整数")
    return int(s)


def read(file, fields):
    with (HERE / file).open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        require(next(rows, None) == fields.split(), "表头不匹配")
        for row in rows:
            require(len(row) == len(fields.split()), "列数不匹配")
            yield row


def usd(nano):
    return f"${Decimal(nano) / 10**9:.9f}".rstrip("0").rstrip(".")


def pct(num, den):
    return f"{Decimal(num) * 100 / den:.1f}%"


def costs():
    expected = {**EXPECTED, **dict.fromkeys(LONG, 5)}
    charges, lengths = {}, {}
    for group, size, fee, tokens in read("costs.csv", "group responses nano_usd median_input_tokens"):
        require(group in expected and group not in charges, "分组未知或重复")
        require(integer(size) == expected[group], "回执数量变化")
        charges[group] = integer(fee)
        if group in LONG:
            lengths[group] = integer(tokens)
        else:
            require(tokens == "", "非长文聚合行不应填写单题中位数")
    require(charges.keys() == expected.keys(), "费用表有缺项")
    require(0 < lengths[LONG[0]] and all(lengths[a] < lengths[b] for a, b in zip(LONG, LONG[1:])),
            "长文代号须按输入长度从短到长排列")
    fixed = sum(charges[x] for x in EXPECTED)
    total = sum(charges.values())
    require(total > 0, "总费用应为正")
    print("全轮", sum(expected.values()), "份回执", usd(total))
    for key in EXPECTED:
        print(f"  {key:16} {expected[key]:4}  {usd(charges[key])}")
    print("非长文合计", sum(EXPECTED.values()), "份回执", usd(fixed))
    for key in LONG:
        print(f"  {key[-1]}  输入中位数 {lengths[key]:6}  五配置合计 {usd(charges[key])}")
    print("长文合计", sum(expected[x] for x in LONG), "份回执", usd(total - fixed),
          "占全轮估算费用", pct(total - fixed, total))
    for count in range(len(LONG) + 1):
        options = [fixed + sum(charges[x] for x in combo) for combo in combinations(LONG, count)]
        print(f"选 {count} 道长文  {len(options)} 种组合  {usd(min(options))} 至 {usd(max(options))}")
    # 两轮都保留所有非长文题。每轮从较短层、较长层各取一道，不看得分。
    rounds = [(LONG[0], LONG[3]), (LONG[1], LONG[2])]
    rotated = 0
    for i, (a, b) in enumerate(rounds, 1):
        fee = fixed + charges[a] + charges[b]
        print(f"轮换第 {i} 轮  {a[-1]} + {b[-1]}  {usd(fee)}")
        rotated += fee
    baseline = 2 * total
    print("两轮全测", usd(baseline), "两轮轮换", usd(rotated),
          "历史模拟少计", pct(baseline - rotated, baseline))
    print("每轮漏掉另外两道，不能对同一长文做跨轮回归比较。")


def grading():
    rows = list(read("grading.csv", "responses original_pass alternate_pass changed"))
    require(len(rows) == 6, "应有六行指令题")
    original = alternate = changes = affected = 0
    for i, row in enumerate(rows, 1):
        n, a, b, c = map(integer, row)
        require(n == 5 and max(a, b, c) <= n, "指令题计数超出范围")
        # 两个通过集合可实现的对称差恰好满足以下边界和奇偶条件。
        require(abs(a - b) <= c <= min(a + b, 2 * n - a - b) and (a + b - c) % 2 == 0,
                "改判计数与两版通过数不相容")
        original += a
        alternate += b
        changes += c
        affected += int(c > 0)
        print(f"匿名行 {i}  原判 {a}/{n}  复判 {b}/{n}  改判 {c} 份")
    print(f"IFBench 抽样  原判 {original}/30  复判 {alternate}/30  "
          f"{changes} 份变化集中在 {affected} 道题，原答未变。")


if __name__ == "__main__":
    costs()
    grading()
