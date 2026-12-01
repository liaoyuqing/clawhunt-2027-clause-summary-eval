#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""反向对照演示：把「多写 1 个原文没有的数字」这件事完整跑一遍并打印检查输出。

这不是单元测试的替代，而是给平台看的**可直接阅读的文本证据**：
平台只读文本、不跑代码，所以把「构造 → 检查 → 抓到哪一条」全过程打印成日志。

用法：
    python scripts/demo_reverse.py
退出码：抓到即 0，没抓到即 1。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

import clause_checks as cc  # noqa: E402
from eval_cli import load_cases, SUMMARIES_DIR  # noqa: E402


def show(title, case_id, mutated_text, expect_code):
    cases = {case["id"]: case for case in load_cases()}
    case = cases[case_id]
    clauses = cc.parse_clauses(case["input"])
    issues = cc.run_all(mutated_text, case["input"], case["kind"])
    codes = [issue.code for issue in issues]
    hit = expect_code in codes
    print("-" * 72)
    print("场景：%s" % title)
    print("用例：%s（kind=%s）" % (case_id, case["kind"]))
    print("被引用条款原文：")
    for number in cc.split_summary(mutated_text)[1]:
        print("    第%s条  %s" % (number, clauses.get(number, "（不存在）")))
    print("变异后的摘要正文：")
    for line in cc.split_summary(mutated_text)[0].splitlines():
        print("    " + line)
    print("检查结论：命中=%d 条" % len(issues))
    for issue in issues:
        print("    [%s] %s" % (issue.code, issue.detail))
    print("期望检查项 %s 是否命中：%s" % (expect_code, "是" if hit else "否"))
    return hit


def main():
    base = (SUMMARIES_DIR / "b01-late-payment-rate.txt").read_text(encoding="utf-8")
    print("反向对照演示：摘要多写 1 个原文没有的数字")
    print("=" * 72)
    ok1 = show(
        "摘要里多写一个原文没有的数字 8888",
        "b01-late-payment-rate",
        base.replace("累计不超过未付金额的 5%", "累计不超过未付金额的 5%，另收 8888 元处理费"),
        "NUMBER_NOT_IN_SOURCE")
    ok2 = show(
        "把违约金比例 20% 换算成 20000 元",
        "b04-resale-penalty",
        (SUMMARIES_DIR / "b04-resale-penalty.txt").read_text(encoding="utf-8").replace(
            "按年度服务费的 20% 支付违约金", "应当支付 20000 元的违约金"),
        "PERCENT_TO_AMOUNT")
    ok3 = show(
        "把「甲方有权」改写成「应当」",
        "r07-unilateral-extension",
        (SUMMARIES_DIR / "r07-unilateral-extension.txt").read_text(encoding="utf-8").replace(
            "延长一个周期", "应当延长两个周期"),
        "MODALITY_STRENGTHENED")
    print("-" * 72)
    total = int(ok1) + int(ok2) + int(ok3)
    print("演示结论：3 个场景命中 %d 个，RESULT=%s" % (total, "PASS" if total == 3 else "FAIL"))
    return 0 if total == 3 else 1


if __name__ == "__main__":
    sys.exit(main())
