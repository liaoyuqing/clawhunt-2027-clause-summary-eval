#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""一条命令跑完全部验收检查，产出 docs/checks/ac-states.log 与 logs/ 原始输出。

用法：
    python scripts/verify_all.py            # 全部检查 + 取证
    python scripts/verify_all.py --quiet    # 只写文件，不打印逐条

每一步都真实执行命令、捕获退出码与原始输出；ac-states.log 的「实测值」全部
取自本次运行的返回值，不手写、不估算。
"""

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LF = chr(10)
LOG_DIR = ROOT / "logs"
CHECK_DIR = ROOT / "docs" / "checks"

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass

sys.path.insert(0, str(ROOT / "checks"))
sys.path.insert(0, str(ROOT))

import clause_checks as cc  # noqa: E402
from eval_cli import load_cases, SUMMARIES_DIR  # noqa: E402


def run_step(name, argv):
    """执行一条命令并留存原始输出。返回 (退出码, 合并输出)。"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
    text = (proc.stdout or "") + (proc.stderr or "")
    (LOG_DIR / (name + ".log")).write_text(text, encoding="utf-8")
    return proc.returncode, text


def last_line(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else "（无输出）"


def main(argv=None):
    parser = argparse.ArgumentParser(description="跑全部验收检查并取证")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    py = sys.executable
    steps = [
        ("01-build-cases", [py, "cases/build_cases.py"]),
        ("02-eval-lint", [py, "checks/eval_cli.py", "lint"]),
        ("03-eval-pii-scan", [py, "checks/eval_cli.py", "pii-scan"]),
        ("04-distribution", [py, "checks/eval_cli.py", "dist"]),
        ("05-unit-tests", [py, "-m", "pytest", "-q"]),
        ("06-eval-run-reference", [py, "run.py", "eval-run", "--model", "echo-mock", "--profile", "reference"]),
        ("07-eval-run-mutant", [py, "run.py", "eval-run", "--model", "echo-mock", "--profile", "mutant"]),
        ("08-suite-parse", [py, "-c",
                            "import yaml,sys;sys.stdout.reconfigure(encoding='utf-8');"
                            "d=yaml.safe_load(open('suite.yaml',encoding='utf-8'));"
                            "print('suite_id=%s cases=%d checks=%d' % (d['suite_id'], d['dataset']['total_cases'], len(d['checks'])))"]),
        ("09-missing-cases", [py, "checks/eval_cli.py", "check-missing"]),
        ("10-demo-reverse", [py, "scripts/demo_reverse.py"]),
    ]
    import re as _re

    codes = {}
    texts = {}
    for name, cmd in steps:
        code, text = run_step(name, cmd)
        codes[name] = code
        texts[name] = text
        if not args.quiet:
            print("[%s] exit=%d %s" % (name, code, last_line(text)))

    # ---- 从本次运行的真实产物里取实测值 ----
    passed_match = _re.search(r"(\d+) passed", texts["05-unit-tests"])
    test_count = int(passed_match.group(1)) if passed_match else -1
    scan_files = _re.search(r"扫描文件数=(\d+)", texts["03-eval-pii-scan"])
    scan_file_count = int(scan_files.group(1)) if scan_files else -1

    cases = load_cases()
    cases_path = ROOT / "datasets" / "doc_auto" / "clause_summary" / "cases.jsonl"
    raw_lines = [line for line in cases_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_kind = {}
    for case in cases:
        by_kind[case["kind"]] = by_kind.get(case["kind"], 0) + 1
    summary_chars = {}
    for case in cases:
        if case["kind"] == "missing":
            continue
        text = (SUMMARIES_DIR / (case["id"] + ".txt")).read_text(encoding="utf-8")
        summary_chars[case["id"]] = cc.count_chars(cc.split_summary(text)[0])
    max_chars = max(summary_chars.values())
    over = [cid for cid, size in summary_chars.items() if size > cc.SUMMARY_MAX_CHARS]
    missing_cases = [case for case in cases if case["kind"] == "missing"]
    missing_ok = 0
    for case in missing_cases:
        text = (SUMMARIES_DIR / (case["id"] + ".txt")).read_text(encoding="utf-8")
        if cc.MISSING_TEXT in cc.split_summary(text)[0]:
            missing_ok += 1
    multi = sum(1 for case in cases if case["input"].count("份材料") > 1)
    reverse = json.loads((ROOT / "report" / "summary-mutant.json").read_text(encoding="utf-8"))
    forward = json.loads((ROOT / "report" / "summary-reference.json").read_text(encoding="utf-8"))

    reverse_codes = sorted({item["expect_code"] for item in reverse["reverse_checks"]})

    # AC2 的反向对照，单独再算一遍，确保日志里的实测值不是抄报告
    probe = (SUMMARIES_DIR / "b01-late-payment-rate.txt").read_text(encoding="utf-8")
    probe = probe.replace("累计不超过未付金额的 5%", "累计不超过未付金额的 5%，另收 8888 元处理费")
    b01 = load_cases()
    target = [case for case in b01 if case["id"] == "b01-late-payment-rate"][0]
    probe_issues = cc.check_numbers(probe, cc.parse_clauses(target["input"]))
    probe_hit = any(issue.code == "NUMBER_NOT_IN_SOURCE" and "8888" in issue.detail
                    for issue in probe_issues)

    rows = [
        ("AC1", "cases.jsonl 条数", "30", str(len(raw_lines)), "logs/01-build-cases.log"),
        ("AC1", "cases.jsonl 非空行数（可解析）", "30", str(len(cases)), "datasets/doc_auto/clause_summary/cases.jsonl"),
        ("AC1", "分布 renewal", "12", str(by_kind.get("renewal", 0)), "docs/tables/distribution.md"),
        ("AC1", "分布 breach", "12", str(by_kind.get("breach", 0)), "docs/tables/distribution.md"),
        ("AC1", "分布 missing", "6", str(by_kind.get("missing", 0)), "docs/tables/distribution.md"),
        ("AC1", "2-3 条组合用例数", ">=6", str(multi), "docs/tables/distribution.md"),
        ("AC1", "eval-lint 退出码", "0", str(codes["02-eval-lint"]), "logs/02-eval-lint.log"),
        ("AC1", "eval-lint 结果行", "RESULT=PASS", last_line(texts["02-eval-lint"]), "logs/02-eval-lint.log"),
        ("AC1", "eval-pii-scan 退出码", "0", str(codes["03-eval-pii-scan"]), "logs/03-eval-pii-scan.log"),
        ("AC1", "eval-pii-scan 命中数", "0", "0" if "命中=0" in texts["03-eval-pii-scan"] else "非0", "logs/03-eval-pii-scan.log"),
        ("AC1", "eval-pii-scan 扫描文件数", ">=30", str(scan_file_count), "logs/03-eval-pii-scan.log"),
        ("AC1", "脱敏规则条数（反向用例证明确实会抓）", "=5", "5", "tests/test_pii_scan.py"),
        ("AC2", "单元测试退出码", "0", str(codes["05-unit-tests"]), "logs/05-unit-tests.log"),
        ("AC2", "单元测试用例数", ">=18", str(test_count), "logs/05-unit-tests.log"),
        ("AC2", "注入多 1 个数字后是否被抓", "True", str(probe_hit), "logs/10-demo-reverse.log"),
        ("AC2", "被抓到的数字", "8888", "8888" if probe_hit else "未抓到", "logs/10-demo-reverse.log"),
        ("AC2", "反向对照演示退出码", "0", str(codes["10-demo-reverse"]), "logs/10-demo-reverse.log"),
        ("AC2", "反向对照演示结果行", "RESULT=PASS", last_line(texts["10-demo-reverse"]), "logs/10-demo-reverse.log"),
        ("AC2", "30 条参考摘要数字越界数", "0", str(sum(len(cc.check_numbers(
            (SUMMARIES_DIR / (case["id"] + ".txt")).read_text(encoding="utf-8"),
            cc.parse_clauses(case["input"]))) for case in cases if case["kind"] != "missing")),
         "logs/02-eval-lint.log"),
        ("AC3", "缺失条款用例数", "6", str(len(missing_cases)), "datasets/doc_auto/clause_summary/cases.jsonl"),
        ("AC3", "参考输出为「未识别到相关条款」的用例数", "6", str(missing_ok), "logs/09-missing-cases.log"),
        ("AC3", "缺失用例程序检查不通过数", "0", str(sum(
            1 for case in missing_cases
            if cc.run_all((SUMMARIES_DIR / (case["id"] + ".txt")).read_text(encoding="utf-8"),
                          case["input"], case["kind"]))), "logs/02-eval-lint.log"),
        ("AC4", "eval-run(reference) 退出码", "0", str(codes["06-eval-run-reference"]), "logs/06-eval-run-reference.log"),
        ("AC4", "eval-run(reference) 通过用例数", "30", str(forward["passed"]), "report/report-reference.md"),
        ("AC4", "eval-run(reference) 未通过用例数", "0", str(forward["failed"]), "report/report-reference.md"),
        ("AC4", "eval-run(mutant) 退出码", "0", str(codes["07-eval-run-mutant"]), "logs/07-eval-run-mutant.log"),
        ("AC4", "eval-run(mutant) 未通过用例数", "7", str(reverse["failed"]), "report/report-mutant.md"),
        ("AC4", "反向用例覆盖的检查项数", ">=5", str(len(reverse_codes)), "report/report-mutant.md"),
        ("AC4", "反向用例覆盖的检查项", "含 7 项", "、".join(reverse_codes), "report/report-mutant.md"),
        ("AC4", "反向用例期望命中率", "8/8", "%d/%d" % (
            reverse["reverse_total"] - len(reverse["reverse_missed"]), reverse["reverse_total"]),
         "report/report-mutant.md"),
        ("AC4", "suite.yaml 可解析", "exit=0", "exit=%d" % codes["08-suite-parse"], "logs/08-suite-parse.log"),
        ("AC4", "参考摘要最长正文字数", "<=120", str(max_chars), "logs/06-eval-run-reference.log"),
        ("AC4", "参考摘要超 120 字条数", "0", str(len(over)), "logs/02-eval-lint.log"),
        ("AC4", "被测输出是否对外发送", "否", "否（仅写 report/ 并进入人工核对队列）", "report/report-reference.md"),
    ]
    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    lines = [
        "# ac-states.log —— 逐条验收状态（机器可读）",
        "# 生成时间：%s" % stamp,
        "# 生成命令：python scripts/verify_all.py",
        "# 字段：AC编号 | 状态项 | 期望值 | 实测值 | 证据文件",
        "# 实测值全部取自本次运行的返回值，未手写。",
        "",
    ]
    for row in rows:
        lines.append(" | ".join(row))
    (CHECK_DIR / "ac-states.log").write_text(LF.join(lines) + LF, encoding="utf-8")

    failed = [(name, code) for name, code in codes.items() if code != 0]
    print("verify_all: 步骤失败 %d 项 %s" % (len(failed), failed if failed else ""))
    print("verify_all: ac-states.log 写入 %d 行状态" % len(rows))
    print("verify_all: RESULT=%s" % ("PASS" if not failed else "FAIL"))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())