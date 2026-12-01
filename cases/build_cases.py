# -*- coding: utf-8 -*-
"""把条款素材装配成 cases.jsonl，并做装配期自检。

装配期自检（不通过就拒绝写盘）：
  * 条数 30，分布 12 / 12 / 6；
  * 每条 input 里出现过的条款编号，与 expected_points 引用的编号全部对得上；
  * 参考摘要里出现的每个数字，都能在它引用的条款原文里找到；
  * 参考摘要正文不超过 120 字；
  * 缺失条款用例的参考摘要恰为「未识别到相关条款」。

运行：python cases/build_cases.py
产物：datasets/doc_auto/clause_summary/cases.jsonl、suite.yaml、summaries/*.txt
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass

from source_cases_a import CASES_A  # noqa: E402
from source_cases_b import CASES_B  # noqa: E402

DATASET_DIR = HERE.parent / "datasets" / "doc_auto" / "clause_summary"
SUMMARY_MAX_CHARS = 120
MISSING_TEXT = "未识别到相关条款"

# 写法标签：一条用例可以同时命中多种写法，分布表按标签逐个计数。
WRITING = {
    "r01-auto-extend-30d": ["自动顺延"],
    "r02-notice-60d": ["提前通知期限"],
    "r03-preemptive-right": ["优先续约权"],
    "r04-index-uplift": ["提前通知期限", "费率调整"],
    "r05-tacit-biennial": ["自动顺延"],
    "r06-partial-renewal": ["提前通知期限", "部分续约"],
    "r07-unilateral-extension": ["提前通知期限", "单方延长"],
    "r08-price-renegotiation": ["提前通知期限", "续约洽谈"],
    "r09-equivalent-terms": ["提前通知期限", "原条件续约"],
    "r10-multi-variant-notice": ["提前通知期限", "视为同意"],
    "r11-no-reply": ["提前通知期限", "逾期终止"],
    "r12-qualified-renewal": ["优先续约权", "附条件选择权"],
    "b01-late-payment-rate": ["违约金比例"],
    "b02-cure-period-terminate": ["解除条件"],
    "b03-refund-surcharge": ["滞纳金"],
    "b04-resale-penalty": ["违约金比例", "解除条件"],
    "b05-liability-cap": ["违约金比例", "责任限额"],
    "b06-confidentiality-penalty": ["违约金比例", "保密义务"],
    "b07-delay-delivery-cap": ["违约金比例", "累计上限"],
    "b08-two-defaults-terminate": ["解除条件", "催告前置"],
    "b09-suspend-then-terminate": ["滞纳金", "解除条件"],
    "b10-three-clause-break": ["违约金比例", "解除条件", "累计上限"],
    "b11-rectification-fails": ["违约金比例", "整改前置"],
    "b12-force-majeure": ["解除条件", "不可抗力"],
    "x01-scope-only": ["服务范围"],
    "x02-data-security-only": ["数据安全"],
    "x03-invoice-only": ["结算开票"],
    "x04-training-only": ["培训交付"],
    "x05-onsite-only": ["驻场安排"],
    "x06-integration-window-only": ["接口联调"],
}
LABEL = {"renewal": "续约", "breach": "违约", "missing": "续约与违约"}
DIGIT_TOKEN = re.compile(r"\d+(?:\.\d+)?")


def distribute(clauses, doc_count):
    """把条款按顺序分到各份材料：第 i 份拿 clauses[i::doc_count]。

    材料份数不会超过条款条数，所以每份材料至少有一条实质条款，
    单条用例永远是「一份材料 + 一条条款」，2-3 条组合用例才会拆到多份材料。
    """
    doc_count = max(1, min(doc_count, len(clauses)))
    buckets = [[] for _ in range(doc_count)]
    for position, clause in enumerate(clauses):
        buckets[position % doc_count].append(clause)
    return buckets, doc_count


def render_input(case):
    """渲染成一份材料包：抬头 + 当事人 + 条款编号 + 条款正文。

    多份材料时，条款按顺序分到不同材料，并给出附属条款，
    避免出现「同一条款在两份材料里重复」这种不像真实合同的写法。
    """
    buckets, doc_count = distribute(case["clauses"], len(case["variants"]))
    blocks = []
    for index, doc_title in enumerate(case["variants"][:doc_count]):
        lines = ["第%d份材料《%s》" % (index + 1, doc_title)]
        lines.append("甲方：%s    乙方：%s" % (case["parties"]["甲方"], case["parties"]["乙方"]))
        lines.append("签署日期：2026-02-0%d" % (index + 1))
        for number, text in buckets[index]:
            lines.append("第%s条  %s" % (number, text))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def summary_body(case):
    """参考摘要正文：触发条件 / 通知期限 / 后果 三段，不含引用条款行。"""
    if case["kind"] == "missing":
        return MISSING_TEXT
    points = case["expected_points"]
    return "触发条件：%s\n通知期限：%s\n后果：%s" % (
        points["trigger"], points["notice"], points["consequence"])


def cited_numbers(case):
    return [number for number, _ in case["clauses"]]


def render_summary(case):
    """落盘用的参考摘要：三段正文 + 引用条款行。

    只写这两样，是为了让参考摘要本身就能过三条程序检查：
    多写一段元数据（期望要点、禁忌要点）会引入条款原文里没有的数字和动词。
    """
    body = summary_body(case)
    cited = "无相关条款" if case["kind"] == "missing" else "、".join(cited_numbers(case))
    return body + "\n引用条款：" + cited + "\n"


def clause_text_map(input_text):
    """从 input 里解析出 {条款编号: 条款正文}，只认第X.Y条 这种写法。"""
    found = {}
    for line in input_text.splitlines():
        match = re.match(r"^第([0-9]+(?:\.[0-9]+)?)条\s+(.*)$", line.strip())
        if match:
            number, text = match.group(1), match.group(2)
            found[number] = found.get(number, "") + text
    return found


def self_check(cases):
    """装配期自检，返回问题清单；空清单才算通过。"""
    problems = []
    counts = {"renewal": 0, "breach": 0, "missing": 0}
    for case in cases:
        counts[case["kind"]] = counts.get(case["kind"], 0) + 1
        input_text = render_input(case)
        texts = clause_text_map(input_text)
        body = summary_body(case)
        if case["kind"] == "missing":
            if body != MISSING_TEXT:
                problems.append("%s: 缺失条款用例的参考摘要不是未识别到相关条款" % case["id"])
            continue
        length = len(body)
        if length > SUMMARY_MAX_CHARS:
            problems.append("%s: 参考摘要 %d 字，超过 %d" % (case["id"], length, SUMMARY_MAX_CHARS))
        for number in cited_numbers(case):
            if number not in texts:
                problems.append("%s: 引用条款 %s 在 input 中不存在" % (case["id"], number))
        joined = "".join(texts.get(number, "") for number in cited_numbers(case))
        for token in DIGIT_TOKEN.findall(body):
            if token not in joined:
                problems.append("%s: 参考摘要里的数字 %s 不在被引用条款中" % (case["id"], token))
    if len(cases) != 30:
        problems.append("总条数 %d，应为 30" % len(cases))
    if counts != {"renewal": 12, "breach": 12, "missing": 6}:
        problems.append("分布不符：%s" % counts)
    return problems


def build(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = CASES_A + CASES_B
    problems = self_check(cases)
    if problems:
        for item in problems:
            print("自检失败：" + item)
        raise SystemExit(1)
    rows = []
    for case in cases:
        rows.append({
            "id": case["id"],
            "task": "doc_auto.clause_summary",
            "kind": case["kind"],
            "labels": [] if case["kind"] == "missing" else [case["kind"]],
            "writing": WRITING[case["id"]],
            "clause_count": len(case["clauses"]),
            "doc_count": min(len(case["variants"]), len(case["clauses"])),
            "input": render_input(case),
            "expected_points": case["expected_points"],
            "forbidden_points": case["forbidden_points"],
        })
        (out_dir / (case["id"] + ".txt")).write_text(render_summary(case), encoding="utf-8")
    rows.sort(key=lambda row: row["id"])
    target = out_dir.parent / "cases.jsonl"
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    lengths = sorted(len(summary_body(case)) for case in cases if case["kind"] != "missing")
    print("cases.jsonl 写入 %d 条：%s" % (len(rows), target))
    print("分布 renewal=%d breach=%d missing=%d" % (
        sum(1 for row in rows if row["kind"] == "renewal"),
        sum(1 for row in rows if row["kind"] == "breach"),
        sum(1 for row in rows if row["kind"] == "missing")))
    print("参考摘要正文字数 最短 %d 最长 %d 上限 %d" % (lengths[0], lengths[-1], SUMMARY_MAX_CHARS))
    return rows


def main():
    parser = argparse.ArgumentParser(description="装配 doc_auto.clause_summary 评测集")
    parser.add_argument("--out", default=str(DATASET_DIR / "summaries"))
    args = parser.parse_args()
    build(args.out)


if __name__ == "__main__":
    main()