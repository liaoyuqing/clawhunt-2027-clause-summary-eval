# -*- coding: utf-8 -*-
"""echo mock 模型：不调用任何外部模型，只按 profile 回放参考摘要或注入错误。

评测集自测必须在没有模型额度时也能跑通，所以这里做一个确定性的假模型：
  * profile=reference：原样回放 cases 里配套的参考摘要（应当全绿）；
  * profile=mutant：按 mock/mutations.json 的指令，对指定用例的参考摘要做定向破坏
    （多写一个数字、把「可以」写成「应当」、把比例换算成金额等），用来证明检查会变红。

返回值统一是「模型输出文本」，与真实模型输出的形状一致：三段正文 + 引用条款行。
"""

import json
from pathlib import Path

MUTATION_FILE = Path(__file__).resolve().parent / "mutations.json"


class EchoModel(object):
    """确定性的假模型。"""

    name = "echo-mock"

    def __init__(self, summaries_dir, profile="reference"):
        self.summaries_dir = Path(summaries_dir)
        self.profile = profile
        self.mutations = {}
        if profile == "mutant":
            spec = json.loads(MUTATION_FILE.read_text(encoding="utf-8"))
            for item in spec["mutations"]:
                self.mutations[item["case_id"]] = item

    def summarize(self, case):
        """按 profile 产出一条摘要文本。"""
        base = (self.summaries_dir / (case["id"] + ".txt")).read_text(encoding="utf-8")
        item = self.mutations.get(case["id"])
        if not item:
            return base
        return self._apply(base, item)

    def _apply(self, text, item):
        op = item["op"]
        if op == "insert":            # 在三段正文里插入一段原文没有的措辞
            return text.replace(item["anchor"], item["anchor"] + item["value"])
        if op == "replace":           # 定向改写（用于情态改写、比例换算）
            return text.replace(item["old"], item["new"])
        if op == "rewrite":           # 整条替换
            return item["value"] + "\n"
        raise ValueError("未知的变异操作：%s" % op)
