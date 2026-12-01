# -*- coding: utf-8 -*-
"""脱敏扫描的反向对照：证明规则确实会变红，而不是永远打印 PASS。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))

import eval_cli  # noqa: E402


def test_real_shaped_mobile_is_flagged():
    """拼接构造一个真实形状的手机号（仓库里不出现连续 11 位字面量），规则必须抓到。"""
    sample = "联系" + "138" + "0013" + "8000" + "即可"
    hits = eval_cli.scan_text(sample)
    assert ("真实手机号", "13800138000") in hits, hits


def test_real_shaped_email_is_flagged():
    sample = "发送到 " + "zhang" + "san" + "@" + "some-company" + ".com"
    hits = eval_cli.scan_text(sample)
    assert [label for label, _ in hits] == ["邮箱地址"], hits


def test_example_domain_email_allowed():
    """示例域名邮箱不算真实个人信息。"""
    hits = eval_cli.scan_text("联系人：" + "reviewer" + "@example" + ".com")
    assert hits == [], hits


def test_fictional_party_names_pass():
    """本套评测集里的虚构当事人写法不应被误判。"""
    hits = eval_cli.scan_text("甲方：丙方示意单位 A7    乙方：乙方示意单位 B3")
    assert hits == [], hits


def test_clause_days_not_flagged_as_bank_account():
    """条款里的天数与比例不能被当成银行账号。"""
    hits = eval_cli.scan_text("届满前 60 日；每日 0.05%；累计不超过 5%；0.08%")
    assert hits == [], hits
