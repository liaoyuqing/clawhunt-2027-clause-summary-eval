#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""eval-run：用 mock 模型跑一遍评测集，跑三条程序检查，生成报告。

子命令：
  eval-run --model echo-mock --profile reference   正常跑（应当全绿）
  eval-run --model echo-mock --profile mutant      反向跑（每条定向破坏都必须被抓）

被测输出只写入 report/ 目录并进入人工核对队列，脚本不做任何网络发送，
也不计算金额——这与需求里「被测输出只进人工核对队列、AI 不计算金额」一致。
"""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "checks"))
sys.path.insert(0, str(HERE / "mock"))

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass

import clause_checks as cc  # noqa: E402
from echo_model import EchoModel  # noqa: E402
from eval_cli import load_cases, DATASET_DIR, SUMMARIES_DIR  # noqa: E402


def run(profile, model_name, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = load_cases()
    model = EchoModel(SUMMARIES_DIR, profile=profile)
    started = time.time()
    rows = []
    for case in cases:
        output = model.summarize(case)
        issues = cc.run_all(output, case["input"], case["kind"])
        rows.append({
            "id": case["id"],
            "kind": case["kind"],
            "model": model_name,
            "profile": profile,
            "passed": not issues,
            "issues": [issue.as_dict() for issue in issues],
            "output_chars": cc.count_chars(cc.split_summary(output)[0]),
            "citations": cc.split_summary(output)[1],
        })
    elapsed = time.time() - started
    results = out_dir / ("results-%s.jsonl" % profile)
    with results.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    passed = sum(1 for row in rows if row["passed"])
    by_kind = {}
    for row in rows:
        slot = by_kind.setdefault(row["kind"], {"total": 0, "passed": 0})
        slot["total"] += 1
        slot["passed"] += 1 if row["passed"] else 0
    report = out_dir / ("report-%s.md" % profile)
    lines = [
        "# eval-run 报告（%s / %s）" % (model_name, profile),
        "",
        "执行方式：本地确定性 mock 模型，全程不联网、不调用外部模型。",
        "被测输出写入本目录，进入人工核对队列，未对外发送。",
        "",
        "| 指标 | 数值 |",
        "| --- | --- |",
        "| 用例数 | %d |" % len(rows),
        "| 通过 | %d |" % passed,
        "| 未通过 | %d |" % (len(rows) - passed),
        "| 耗时(秒) | %.3f |" % elapsed,
        "",
        "| kind | 用例数 | 通过 |",
        "| --- | --- | --- |",
    ]
    for kind in ("renewal", "breach", "missing"):
        slot = by_kind.get(kind, {"total": 0, "passed": 0})
        lines.append("| %s | %d | %d |" % (kind, slot["total"], slot["passed"]))
    lines += [
        "",
        "## 触发检查的用例",
        "",
        "| 用例 | 未通过项 | 说明 |",
        "| --- | --- | --- |",
    ]
    failed = [row for row in rows if not row["passed"]]
    if not failed:
        lines.append("| 无 | - | 全部用例通过三条程序检查 |")
    for row in failed:
        codes = "、".join(issue["code"] for issue in row["issues"])
        detail = row["issues"][0]["detail"].replace("|", "\\|")
        lines.append("| %s | %s | %s |" % (row["id"], codes, detail))
    expect_rows = []
    if profile == "mutant":
        for item in model.mutations.values():
            row = next(r for r in rows if r["id"] == item["case_id"])
            got = [issue["code"] for issue in row["issues"]]
            for code in item["expect"]:
                expect_rows.append({
                    "case_id": item["case_id"],
                    "mutation": item["name"],
                    "expect_code": code,
                    "hit": code in got,
                })
        lines += ["", "## 反向用例逐条命中表", "",
                  "| 用例 | 变异动作 | 期望检查项 | 是否命中 |", "| --- | --- | --- | --- |"]
        for item in expect_rows:
            lines.append("| %s | %s | %s | %s |" % (
                item["case_id"], item["mutation"], item["expect_code"],
                "命中" if item["hit"] else "未命中"))
        missed = [item for item in expect_rows if not item["hit"]]
        lines += ["", "反向命中 %d/%d，未命中 %d 条。" % (
            len(expect_rows) - len(missed), len(expect_rows), len(missed))]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / ("summary-%s.json" % profile)).write_text(
        json.dumps({
            "model": model_name,
            "profile": profile,
            "cases": len(rows),
            "passed": passed,
            "failed": len(rows) - passed,
            "elapsed_seconds": round(elapsed, 3),
            "by_kind": by_kind,
            "failing_cases": [row["id"] for row in failed],
            "reverse_checks": expect_rows,
            "reverse_total": len(expect_rows),
            "reverse_missed": [item for item in expect_rows if not item["hit"]],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("eval-run profile=%s 用例=%d 通过=%d 未通过=%d 耗时=%.3fs" % (
        profile, len(rows), passed, len(rows) - passed, elapsed))
    print("报告：" + report.as_posix())
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(prog="run", description="用 mock 模型跑评测集并出报告")
    sub = parser.add_subparsers(dest="cmd", required=True)
    item = sub.add_parser("eval-run", help="跑一遍评测集并生成报告")
    item.add_argument("--model", default="echo-mock", choices=["echo-mock"])
    item.add_argument("--profile", default="reference", choices=["reference", "mutant"])
    item.add_argument("--out", default=str(HERE / "report"))
    args = parser.parse_args(argv)
    rows = run(args.profile, args.model, args.out)
    failed = [row for row in rows if not row["passed"]]
    if args.profile == "reference":
        return 1 if failed else 0
    # mutant 模式的「通过」定义为：每条定向破坏都被对应的检查项抓到。
    # 有变异没被抓到，或者一条都没判失败，都算失败。
    summary = json.loads((Path(args.out) / "summary-mutant.json").read_text(encoding="utf-8"))
    if not failed:
        return 1
    return 0 if not summary["reverse_missed"] else 1


if __name__ == "__main__":
    sys.exit(main())