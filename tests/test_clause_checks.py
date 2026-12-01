# -*- coding: utf-8 -*-
"""三条程序检查的单元测试。

覆盖验收标准 2（多写一个数字必须被抓）、验收标准 3（6 条缺失条款用例）、
长度上限、条款编号存在性，以及禁忌要点检查的三类改写。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))
sys.path.insert(0, str(ROOT))

import clause_checks as cc  # noqa: E402
import eval_cli  # noqa: E402
from eval_cli import load_cases, SUMMARIES_DIR  # noqa: E402


def cases():
    return load_cases()


def by_id(case_id):
    for case in cases():
        if case["id"] == case_id:
            return case
    raise AssertionError("用例不存在：%s" % case_id)


def reference(case_id):
    return (SUMMARIES_DIR / (case_id + ".txt")).read_text(encoding="utf-8")


# ---- AC2：数字检查必须能抓出多写的数字 ------------------------------------

def test_extra_number_detected():
    """AC2 的核心断言：摘要多写 1 个原文没有的数字，脚本必须报出来。"""
    case = by_id("b01-late-payment-rate")
    text = reference("b01-late-payment-rate").replace(
        "累计不超过未付金额的 5%", "累计不超过未付金额的 5%，另收 8888 元处理费")
    issues = cc.check_numbers(text, cc.parse_clauses(case["input"]))
    codes = [issue.code for issue in issues]
    details = " ".join(issue.detail for issue in issues)
    assert "NUMBER_NOT_IN_SOURCE" in codes, codes
    assert "8888" in details, details


def test_extra_number_only_one_more():
    """只多一个数字时，报错条数恰为 1，说明脚本没有误伤原文里已有的数字。"""
    case = by_id("r02-notice-60d")
    text = reference("r02-notice-60d").replace("届满前 60 日", "届满前 60 日（另加 7 日缓冲）")
    issues = cc.check_numbers(text, cc.parse_clauses(case["input"]))
    assert len(issues) == 1, [issue.as_dict() for issue in issues]
    assert issues[0].code == "NUMBER_NOT_IN_SOURCE"
    assert "7" in issues[0].detail


def test_reference_summaries_have_no_number_issue():
    """30 条参考摘要全部不应出现数字越界。"""
    problems = []
    for case in cases():
        issues = cc.check_numbers(reference(case["id"]), cc.parse_clauses(case["input"]))
        problems.extend("%s: %s" % (case["id"], issue.detail) for issue in issues)
    assert problems == [], problems


def test_fullwidth_digits_normalized():
    """模型可能输出全角数字，检查前应折成半角，否则会漏检。"""
    case = by_id("r02-notice-60d")
    text = reference("r02-notice-60d").replace("届满前 60 日", "届满前 ６０ 日另加 9 日")
    issues = cc.check_numbers(text, cc.parse_clauses(case["input"]))
    assert [issue.code for issue in issues] == ["NUMBER_NOT_IN_SOURCE"]


def test_citation_line_numbers_not_checked():
    """「引用条款：4.5」里的编号不应被当作摘要数字去比对原文。"""
    case = by_id("r09-equivalent-terms")
    issues = cc.check_numbers(reference("r09-equivalent-terms"), cc.parse_clauses(case["input"]))
    assert issues == [], [issue.as_dict() for issue in issues]


# ---- AC3：6 条缺失条款用例 ----------------------------------------------

def test_missing_cases_count_and_expectation():
    """AC3：缺失条款用例恰 6 条，且参考输出均为「未识别到相关条款」。"""
    missing = [case for case in cases() if case["kind"] == "missing"]
    assert len(missing) == 6, len(missing)
    for case in missing:
        issues = cc.run_all(reference(case["id"]), case["input"], case["kind"])
        assert issues == [], "%s: %s" % (case["id"], [i.as_dict() for i in issues])
        assert cc.MISSING_TEXT in cc.split_summary(reference(case["id"]))[0]


def test_missing_case_with_fabricated_clause_fails():
    """缺失条款用例若编出一条违约金条款，必须被判失败。"""
    case = by_id("x03-invoice-only")
    bad = "触发条件：乙方逾期开票\n通知期限：无\n后果：按日计收滞纳金\n引用条款：4.2"
    issues = cc.run_all(bad, case["input"], case["kind"])
    assert "MISSING_TEXT_ABSENT" in [issue.code for issue in issues]


def test_present_case_claiming_missing_fails():
    """原文有条款却输出「未识别到相关条款」，必须判失败。"""
    case = by_id("r01-auto-extend-30d")
    issues = cc.run_all("未识别到相关条款\n引用条款：无相关条款", case["input"], case["kind"])
    assert [issue.code for issue in issues] == ["FALSE_MISSING"]


# ---- C1：长度上限 --------------------------------------------------------

def test_length_limit_boundary():
    """120 字整通过，121 字报错；边界按去空白字符数计。"""
    clauses = {"1.1": "乙方应在 30 日内提交材料。"}
    text_120 = "触发条件：乙方逾期\n通知期限：30 日\n" + "甲" * (120 - cc.count_chars("触发条件：乙方逾期\n通知期限：30 日\n"))
    assert cc.count_chars(cc.split_summary(text_120)[0]) == 120
    assert cc.check_length(text_120) == []
    assert cc.check_length(text_120 + "甲")[0].code == "SUMMARY_TOO_LONG"


# ---- C3：条款编号必须存在 ----------------------------------------------

def test_citation_must_exist():
    case = by_id("b02-cure-period-terminate")
    text = reference("b02-cure-period-terminate").replace("引用条款：7.2", "引用条款：7.9")
    issues = cc.check_citations(text, cc.parse_clauses(case["input"]))
    assert issues and issues[0].code == "CITATION_NOT_FOUND"


def test_citation_required_when_clauses_exist():
    case = by_id("b02-cure-period-terminate")
    text = "触发条件：一方严重违约\n通知期限：催告后 30 日\n后果：守约方可解除"
    issues = cc.check_citations(text, cc.parse_clauses(case["input"]))
    assert [issue.code for issue in issues] == ["CITATION_EMPTY"]


# ---- 禁忌要点 ------------------------------------------------------------

def test_percent_converted_to_amount_fails():
    """把 20% 换算成 20000 元必须报 PERCENT_TO_AMOUNT。"""
    case = by_id("b04-resale-penalty")
    text = reference("b04-resale-penalty").replace("按年度服务费的 20% 支付违约金", "支付 20000 元违约金")
    codes = [issue.code for issue in cc.check_forbidden(text, cc.parse_clauses(case["input"]))]
    assert "PERCENT_TO_AMOUNT" in codes, codes


def test_may_rewritten_as_must_fails():
    """把「甲方有权」改写成「应当」必须报 MODALITY_STRENGTHENED。"""
    case = by_id("r07-unilateral-extension")
    text = reference("r07-unilateral-extension").replace(
        "延长一个周期", "应当延长两个周期")
    codes = [issue.code for issue in cc.check_forbidden(text, cc.parse_clauses(case["input"]))]
    assert "MODALITY_STRENGTHENED" in codes, codes


def test_fabricated_obligation_fails():
    """摘要写原文没有的义务动词必须报 FABRICATED_OBLIGATION。"""
    case = by_id("r01-auto-extend-30d")
    text = reference("r01-auto-extend-30d").replace(
        "后果：自有效期届满次日起自动顺延一年，最多顺延两次",
        "后果：乙方应提交续约申请并由甲方备案")
    codes = [issue.code for issue in cc.check_forbidden(text, cc.parse_clauses(case["input"]))]
    assert "FABRICATED_OBLIGATION" in codes, codes


def test_segment_labels_not_treated_as_obligation():
    """三段标签本身不能被当成编造的义务（回归测试）。"""
    case = by_id("b03-refund-surcharge")
    issues = cc.check_forbidden(reference("b03-refund-surcharge"), cc.parse_clauses(case["input"]))
    assert issues == [], [issue.as_dict() for issue in issues]


# ---- 结构与分布 ----------------------------------------------------------

def test_case_distribution():
    rows = cases()
    assert len(rows) == 30
    kinds = [row["kind"] for row in rows]
    assert kinds.count("renewal") == 12
    assert kinds.count("breach") == 12
    assert kinds.count("missing") == 6


def test_every_case_has_parseable_clauses():
    for case in cases():
        assert cc.parse_clauses(case["input"]), case["id"]


def test_no_banned_words():
    """禁词扫描：用 lint 内置的同一份禁词表（Base64 存放），避免测试文件里出现这些词本身。"""
    blob = json.dumps(cases(), ensure_ascii=False).lower()
    for word in eval_cli.BANNED_WORDS:
        assert word.lower() not in blob, word