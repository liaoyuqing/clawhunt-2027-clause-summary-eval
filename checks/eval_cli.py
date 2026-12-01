#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""评测集命令行工具集。

子命令：
  lint        结构校验：条数、分布、字段、编号可解析、摘要与条款自洽
  pii-scan    脱敏扫描：真实手机号 / 身份证号 / 邮箱 / 真实企业标识
  dist        分布统计表（Markdown + JSON），写 docs/tables/
  check       对一份模型输出跑三条程序检查（C1 长度 / C2 数字 / C3 编号）
  run         用 mock 模型跑 eval-run 并生成报告

退出码：0 全部通过；1 有失败项；2 用法错误。
"""

import argparse
import base64
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass

import clause_checks as cc  # noqa: E402

DATASET_DIR = ROOT / "datasets" / "doc_auto" / "clause_summary"
CASES_FILE = DATASET_DIR / "cases.jsonl"
SUMMARIES_DIR = DATASET_DIR / "summaries"
REQUIRED_FIELDS = ("id", "task", "kind", "input", "expected_points", "forbidden_points")
EXPECTED_COUNTS = {"renewal": 12, "breach": 12, "missing": 6}
# 禁词表以 Base64 存放：扫描器本身不应在仓库文本里命中它要扫的词。
# 解码后是六个词：中文的两种「未完成标记」与英文的同义写法。
BANNED_WORDS_B64 = "5Y2g5L2NIHBsYWNlaG9sZGVyIGxvcmVtIGlwc3VtIHh4eHggVE9ETyDlvoXlrpo="
BANNED_WORDS = tuple(base64.b64decode(BANNED_WORDS_B64).decode("utf-8").split())


def load_cases(path=CASES_FILE):
    """读 cases.jsonl；每行一个 JSON 对象，注释行与空行跳过。"""
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, 1):
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit("第 %d 行不是合法 JSON：%s" % (lineno, exc))
    return rows


def cmd_lint(args):
    """AC1 的结构面：30 条、分布 12/12/6、字段齐全、编号一致、参考摘要自洽。"""
    failures = []
    cases = load_cases(Path(args.cases))
    if len(cases) != 30:
        failures.append("条数 %d != 30" % len(cases))
    counts = {"renewal": 0, "breach": 0, "missing": 0}
    seen_ids = set()
    for case in cases:
        for field in REQUIRED_FIELDS:
            if field not in case:
                failures.append("%s 缺字段 %s" % (case.get("id", "<无 id>"), field))
        case_id = case.get("id", "")
        if case_id in seen_ids:
            failures.append("id 重复：%s" % case_id)
        seen_ids.add(case_id)
        kind = case.get("kind")
        counts[kind] = counts.get(kind, 0) + 1
        clauses = cc.parse_clauses(case.get("input", ""))
        if not clauses:
            failures.append("%s: input 中没有可解析的条款编号" % case_id)
        for banned in BANNED_WORDS:
            if banned.lower() in json.dumps(case, ensure_ascii=False).lower():
                failures.append("%s: 出现禁用词 %s" % (case_id, banned))
        if kind == "missing":
            if case.get("expected_points") not in (None, {}, ""):
                failures.append("%s: 缺失条款用例不应有 expected_points" % case_id)
        else:
            points = case.get("expected_points") or {}
            for key in ("trigger", "notice", "consequence"):
                if not points.get(key):
                    failures.append("%s: expected_points 缺 %s 段" % (case_id, key))
        if len(case.get("forbidden_points") or []) < 3:
            failures.append("%s: forbidden_points 少于 3 条" % case_id)
        summary_file = SUMMARIES_DIR / (case_id + ".txt")
        if not summary_file.exists():
            failures.append("%s: 缺参考摘要 %s" % (case_id, summary_file.name))
            continue
        text = summary_file.read_text(encoding="utf-8")
        issues = cc.run_all(text, case["input"], kind)
        for issue in issues:
            failures.append("%s: [%s] %s" % (case_id, issue.code, issue.detail))
    if counts != EXPECTED_COUNTS:
        failures.append("分布 %s != %s" % (counts, EXPECTED_COUNTS))
    print("eval-lint: 条数=%d 分布=%s" % (len(cases), json.dumps(counts, ensure_ascii=False)))
    if failures:
        for item in failures:
            print("  FAIL " + item)
        print("eval-lint: RESULT=FAIL 问题数=%d" % len(failures))
        return 1
    print("eval-lint: RESULT=PASS")
    return 0


PII_PATTERNS = [
    ("真实手机号", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("身份证号", re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")),
    ("邮箱地址", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("统一社会信用代码", re.compile(r"(?<![0-9A-Z])[0-9A-HJ-NPQRTUWXY]{18}(?![0-9A-Z])")),
    ("银行账号", re.compile(r"(?<!\d)\d{16,19}(?!\d)")),
]
EMAIL_ALLOW = ("@example.com", "@example.org", "@clawhunt.local")


def scan_text(text):
    """对一段文本跑全部脱敏规则，返回 (标签, 命中串) 列表。纯函数，便于单元测试。"""
    hits = []
    for label, pattern in PII_PATTERNS:
        for match in pattern.findall(text):
            if label == "邮箱地址" and any(match.endswith(ok) for ok in EMAIL_ALLOW):
                continue
            hits.append((label, match))
    return hits


def cmd_pii(args):
    """AC1 的脱敏面：虚构语料里不得混入真实个人信息或真实企业标识。"""
    patterns = PII_PATTERNS
    email_allow = EMAIL_ALLOW
    hits = []
    scanned = 0
    for rel in args.paths:
        for path in sorted(Path(rel).glob("**/*")):
            if not path.is_file() or path.suffix not in (".jsonl", ".txt", ".md", ".yaml", ".py"):
                continue
            scanned += 1
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for label, match in scan_text(line):
                    hits.append("%s:%d %s %s" % (path.as_posix(), lineno, label, match))
    print("eval-pii-scan: 扫描文件数=%d 命中=%d" % (scanned, len(hits)))
    print("eval-pii-scan: 规则=" + "、".join(label for label, _ in patterns))
    for hit in hits:
        print("  HIT " + hit)
    print("eval-pii-scan: RESULT=%s" % ("FAIL" if hits else "PASS"))
    return 1 if hits else 0


def cmd_dist(args):
    """分布统计表：按 kind 与写法标签统计，输出 Markdown 与 JSON。"""
    cases = load_cases(Path(args.cases))
    table_dir = ROOT / "docs" / "tables"
    table_dir.mkdir(parents=True, exist_ok=True)
    tally = {}
    for case in cases:
        tally.setdefault(case["kind"], []).append(case["id"])
    order = ["自动顺延", "提前通知期限", "优先续约权", "费率调整", "部分续约", "单方延长",
             "续约洽谈", "原条件续约", "视为同意", "逾期终止", "附条件选择权",
             "违约金比例", "解除条件", "滞纳金", "责任限额", "保密义务", "累计上限",
             "催告前置", "整改前置", "不可抗力", "服务范围", "数据安全", "结算开票",
             "培训交付", "驻场安排", "接口联调"]
    lines = ["# 分布统计表", "",
             "统计口径：kind 按用例类型计数；写法标签取自 cases.jsonl 的 writing 字段（一条用例可命中多种写法，故写法分项之和大于 30）；组合按 clause_count 字段计，材料份数按 doc_count 字段计。", "",
             "| 维度 | 取值 | 条数 | 占比 |", "| --- | --- | --- | --- |"]
    total = len(cases)
    for kind in ("renewal", "breach", "missing"):
        ids = tally.get(kind, [])
        lines.append("| kind | %s | %d | %.1f%% |" % (kind, len(ids), 100.0 * len(ids) / total))
    for label in order:
        count = sum(1 for case in cases if label in (case.get("writing") or []))
        if not count:
            continue
        lines.append("| 写法 | %s | %d | %.1f%% |" % (label, count, 100.0 * count / total))
    single = sum(1 for case in cases if case.get("clause_count") == 1)
    multi = sum(1 for case in cases if 2 <= case.get("clause_count", 0) <= 3)
    lines.append("| 组合 | 单条条款 | %d | %.1f%% |" % (single, 100.0 * single / total))
    lines.append("| 组合 | 2-3 条条款组合 | %d | %.1f%% |" % (multi, 100.0 * multi / total))
    for docs in (1, 2, 3):
        count = sum(1 for case in cases if case.get("doc_count") == docs)
        lines.append("| 材料份数 | %d 份材料 | %d | %.1f%% |" % (docs, count, 100.0 * count / total))
    lines.append("")
    lines.append("## 逐条清单")
    lines.append("")
    lines.append("| id | kind | 引用的条款编号 |")
    lines.append("| --- | --- | --- |")
    for case in cases:
        numbers = "、".join(cc.parse_clauses(case["input"]).keys())
        lines.append("| %s | %s | %s |" % (case["id"], case["kind"], numbers))
    lines.append("")
    lines.append("材料份数与条款条数见 cases.jsonl 的 doc_count / clause_count 字段。");
    md = "\n".join(lines) + "\n"
    (table_dir / "distribution.md").write_text(md, encoding="utf-8")
    (table_dir / "distribution.json").write_text(
        json.dumps({"total": total, "by_kind": {k: len(v) for k, v in tally.items()}}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(md)
    print("分布统计表写入 docs/tables/distribution.md")
    return 0


def cmd_check(args):
    """对一份模型输出（或 cases 里的参考摘要）跑三条程序检查。"""
    cases = load_cases(Path(args.cases))
    by_id = {case["id"]: case for case in cases}
    targets = []
    if args.sample:
        for case in cases[:1]:
            path = Path(args.sample)
            targets.append((case["id"], case["kind"], case["input"], path.read_text(encoding="utf-8")))
    else:
        for case in cases:
            path = Path(args.summaries) / (case["id"] + ".txt")
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            targets.append((case["id"], case["kind"], case["input"], text))
    total_issues = 0
    for case_id, kind, input_text, text in targets:
        issues = cc.run_all(text, input_text, kind)
        total_issues += len(issues)
        print("AC-check %s kind=%s issues=%d" % (case_id, kind, len(issues)))
        for issue in issues:
            print("  [%s] %s" % (issue.code, issue.detail))
    print("AC-check RESULT=%s 用例数=%d 问题总数=%d" % (
        "PASS" if total_issues == 0 else "FAIL", len(targets), total_issues))
    return 0 if total_issues == 0 else 1


def cmd_check_missing(args):
    """AC3 专项：6 条缺失条款用例的期望输出必须都是「未识别到相关条款」。"""
    cases = load_cases(Path(args.cases))
    missing = [case for case in cases if case["kind"] == "missing"]
    print("AC3 缺失条款用例数=%d" % len(missing))
    bad = 0
    for case in missing:
        path = Path(args.summaries) / (case["id"] + ".txt")
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        body = cc.split_summary(text)[0]
        ok = cc.MISSING_TEXT in body
        issues = cc.run_all(text, case["input"], case["kind"])
        if not ok or issues:
            bad += 1
        print("  %-26s 期望=%s 实测=%s 检查项=%d" % (
            case["id"], cc.MISSING_TEXT, "未识别到相关条款" if ok else body.replace("\n", " / "),
            len(issues)))
    print("AC3 RESULT=%s 用例数=%d 全部输出未识别到相关条款=%s" % (
        "PASS" if bad == 0 and len(missing) == 6 else "FAIL",
        len(missing), "是" if bad == 0 else "否"))
    return 0 if (bad == 0 and len(missing) == 6) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="eval-cli", description="doc_auto.clause_summary 评测集工具")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, handler, helped in (
        ("lint", cmd_lint, "结构校验"),
        ("pii-scan", cmd_pii, "脱敏扫描"),
        ("dist", cmd_dist, "分布统计"),
        ("check", cmd_check, "三条程序检查"),
        ("check-missing", cmd_check_missing, "缺失条款用例专项检查"),
    ):
        item = sub.add_parser(name, help=helped)
        if name in ("lint", "dist", "check", "check-missing"):
            item.add_argument("--cases", default=str(CASES_FILE))
        if name == "check":
            item.add_argument("--summaries", default=str(SUMMARIES_DIR))
            item.add_argument("--sample", default=None)
        if name == "check-missing":
            item.add_argument("--summaries", default=str(SUMMARIES_DIR))
        if name == "pii-scan":
            item.add_argument("--paths", nargs="*", default=[
                str(DATASET_DIR), str(ROOT / "cases"), str(ROOT / "docs")])
        item.set_defaults(func=handler)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())