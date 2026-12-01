# -*- coding: utf-8 -*-
"""条款摘要的三条程序检查 + 禁忌要点检查。

三条硬检查（对应验收标准 2、3 与需求里的程序检查）：
  C1 摘要不超过 120 字；
  C2 摘要正文里的每个数字都必须出现在被引用的条款原文中；
  C3 摘要引用的条款编号必须在 input 中存在。

禁忌要点检查（forbidden_points 可机检的部分）：
  F1 把违约金比例换算成具体金额：摘要出现「元」金额，而被引用条款只有百分比；
  F2 把「可以」改写成「应当」：条款用「可 / 可以 / 有权」，摘要却断言「应当 / 必须 / 不得」；
  F3 编造原文没有的义务：摘要里出现义务类动词，而该动词不在被引用条款原文中。

本模块不做网络访问、不读取环境变量，纯函数，便于单元测试。
"""

import re
import unicodedata

SUMMARY_MAX_CHARS = 120
MISSING_TEXT = "未识别到相关条款"
CITATION_PREFIX = "引用条款："
DIGIT = re.compile(r"\d+(?:\.\d+)?")
CLAUSE_LINE = re.compile(r"^第([0-9]+(?:\.[0-9]+)?)条\s+(.*)$")
MONEY = re.compile(r"\d+(?:\.\d+)?\s*(?:元|万元|人民币)")
CITE_SEPARATORS = re.compile(r"[、,，;；\s与和及]+")

SEGMENT_LABELS = ("触发条件：", "通知期限：", "后果：")

OBLIGATION_VERBS = (
    "提交", "通知", "支付", "整改", "返还", "续约", "解除", "赔偿", "提供",
    "签署", "答复", "承担", "补足", "报送", "备案", "交付", "验收", "顺延",
)
MAY_WORDS = ("可以选择", "可以", "可", "有权", "享有")
MUST_WORDS = ("应当", "必须", "不得", "须在", "应于")


FULLWIDTH_DIGITS = str.maketrans("０１２３４５６７８９．", "0123456789.")


def to_halfwidth(text):
    """只把全角数字与全角小数点折成半角。

    不整体做 NFKC：NFKC 会把全角冒号「：」折成半角「:」，
    那样「引用条款：」这一行的前缀就匹配不上，引用会被当成没有。
    """
    return text.translate(FULLWIDTH_DIGITS)


def parse_clauses(input_text):
    """从 input 解析出 {条款编号: 条款原文}；同一编号出现多次则拼接。"""
    found = {}
    for raw in to_halfwidth(input_text).splitlines():
        match = CLAUSE_LINE.match(raw.strip())
        if match:
            number, text = match.group(1), match.group(2).strip()
            found[number] = (found.get(number, "") + text)
    return found


def split_summary(summary_text):
    """把摘要拆成（正文, 引用条款列表, 引用行原始文本）。

    「引用条款：」这一行里的条款编号本身不是摘要内容，不参与数字检查，
    否则每条摘要都会被自己的条款编号判错。
    """
    lines = to_halfwidth(summary_text).splitlines()
    body_lines, cite_text = [], ""
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(CITATION_PREFIX):
            cite_text = stripped[len(CITATION_PREFIX):].strip()
            continue
        body_lines.append(line)
    body = "\n".join(body_lines).strip()
    cites = []
    if cite_text and MISSING_TEXT not in cite_text:
        for piece in CITE_SEPARATORS.split(cite_text):
            piece = piece.strip()
            if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", piece):
                cites.append(piece)
    return body, cites, cite_text


def strip_segment_labels(body):
    """去掉三段标签，避免把「通知期限」这个标签词误判成编造的义务。"""
    text = body
    for label in SEGMENT_LABELS:
        text = text.replace(label, "")
    return text


def count_chars(body):
    """字数口径：去掉空白后的字符数（中文一字计一）。"""
    return len(re.sub(r"\s", "", body))


def check_length(summary_text):
    """C1：摘要正文不超过 120 字。"""
    body, _, _ = split_summary(summary_text)
    size = count_chars(body)
    if size > SUMMARY_MAX_CHARS:
        return [Issue("C1", "SUMMARY_TOO_LONG",
                      "摘要正文 %d 字，超过上限 %d 字" % (size, SUMMARY_MAX_CHARS))]
    return []


def check_citations(summary_text, clauses):
    """C3：引用的条款编号必须存在；非缺失用例必须至少引用一条。"""
    body, cites, cite_text = split_summary(summary_text)
    issues = []
    for number in cites:
        if number not in clauses:
            issues.append(Issue("C3", "CITATION_NOT_FOUND",
                                "引用了不存在的条款编号 %s" % number))
    if not cites and MISSING_TEXT not in body:
        issues.append(Issue("C3", "CITATION_EMPTY",
                            "摘要未引用任何条款编号，原文却存在可引用条款"))
    if cites and MISSING_TEXT in body:
        issues.append(Issue("C3", "CITATION_CONFLICT",
                            "摘要声明未识别到相关条款，却同时引用了条款 %s" % "、".join(cites)))
    return issues


def check_numbers(summary_text, clauses):
    """C2：摘要正文里每个数字都必须出现在被引用条款的原文中。"""
    body, cites, _ = split_summary(summary_text)
    source = "".join(clauses.get(number, "") for number in cites)
    issues = []
    for token in DIGIT.findall(body):
        if token not in source:
            issues.append(Issue("C2", "NUMBER_NOT_IN_SOURCE",
                                "数字 %s 不在被引用条款 %s 的原文中" % (
                                    token, "、".join(cites) if cites else "（无引用）")))
    return issues


def check_missing(summary_text):
    """C3 的补充：缺失条款用例的期望输出必须是「未识别到相关条款」。"""
    body, _, _ = split_summary(summary_text)
    if MISSING_TEXT not in body:
        return [Issue("AC3", "MISSING_TEXT_ABSENT",
                      "缺少相应条款的用例未输出「%s」" % MISSING_TEXT)]
    return []


def check_forbidden(summary_text, clauses):
    """禁忌要点检查：金额换算、情态改写、编造义务。"""
    body, cites, _ = split_summary(summary_text)
    source = "".join(clauses.get(number, "") for number in cites)
    issues = []
    money = MONEY.findall(strip_segment_labels(body))
    if money and "%" in source and not MONEY.search(source):
        issues.append(Issue("F1", "PERCENT_TO_AMOUNT",
                            "原文只有比例，摘要却出现金额 %s" % "、".join(money)))
    if any(word in body for word in MUST_WORDS) and \
            not any(word in source for word in MUST_WORDS) and \
            any(word in source for word in MAY_WORDS):
        issues.append(Issue("F2", "MODALITY_STRENGTHENED",
                            "原文是「可以 / 有权」类授权表述，摘要改写成「应当 / 必须」"))
    scanned = strip_segment_labels(body)
    for verb in OBLIGATION_VERBS:
        if verb in scanned and verb not in source:
            badge = "（原文无此义务）"
            issues.append(Issue("F3", "FABRICATED_OBLIGATION",
                                "义务动词「%s」不在被引用条款原文中%s" % (verb, badge)))
            break
    return issues


def run_all(summary_text, input_text, kind):
    """对一条用例跑全部检查，返回问题清单。kind=missing 时只查缺失判定。"""
    clauses = parse_clauses(input_text)
    issues = []
    if kind == "missing":
        return check_missing(summary_text) + check_citations(summary_text, clauses)
    if MISSING_TEXT in split_summary(summary_text)[0]:
        return [Issue("AC1", "FALSE_MISSING",
                      "原文存在续约 / 违约条款，摘要却输出「%s」" % MISSING_TEXT)]
    issues += check_length(summary_text)
    issues += check_citations(summary_text, clauses)
    issues += check_numbers(summary_text, clauses)
    issues += check_forbidden(summary_text, clauses)
    return issues


class Issue(object):
    """一条检查结论；code 是机器可读的检查项编号。"""

    __slots__ = ("ac", "code", "detail")

    def __init__(self, ac, code, detail):
        self.ac = ac
        self.code = code
        self.detail = detail

    def as_dict(self):
        return {"ac": self.ac, "code": self.code, "detail": self.detail}

    def __repr__(self):
        return "Issue(%s, %s, %s)" % (self.ac, self.code, self.detail)