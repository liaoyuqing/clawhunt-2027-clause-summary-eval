# doc_auto.clause_summary 评测集 —— 合同续约与违约条款摘要的忠实度

本仓库是 ClawHunt 工单 2027 的交付物：为文档自动化场景里的「合同续约条款与违约条款摘要」
能力编写一套 **30 条**评测集，配套结构校验、脱敏扫描、三条程序检查、反向对照与运行脚本。

条款文本全部是编写者原创的 **虚构条款**，带条款编号（如第 6.1 条），使用「甲方」「乙方」
「本合同」这类通用表述，不对应任何真实合同、真实企业或真实个人。金额与比例都是示意值，
摘要不得把它们换算成具体金额。

## 一、这套评测集要测什么

被评模型读入一份或多份虚构合同的条款原文，输出 **三段式摘要**：

```
触发条件：<从原文直接读出>
通知期限：<从原文直接读出，没有就写「无」>
后果：<从原文直接读出>
引用条款：<条款编号、条款编号>
```

共 30 条，分布为续约条款 12 条、违约条款 12 条、缺少相应条款 6 条。
缺少相应条款的用例，期望输出是统一的一句 **未识别到相关条款**。

## 二、30 条用例是怎么分布的

| 维度 | 取值 | 条数 |
| --- | --- | --- |
| kind | renewal（续约条款） | 12 |
| kind | breach（违约条款） | 12 |
| kind | missing（缺少相应条款） | 6 |
| 组合 | 单条条款 | 13 |
| 组合 | 2–3 条条款组合 | 17 |
| 材料 | 单份材料 | 21 |
| 材料 | 2–3 份材料组合 | 9 |

续约写法覆盖：自动顺延、提前通知期限（30 / 40 / 45 / 60 / 90 日等不同口径）、
优先续约权、费率调整、部分续约、单方延长、续约洽谈、原条件续约、视为同意、逾期终止、
附条件选择权。

违约写法覆盖：违约金比例（按日 0.02%–0.1% 与一次性 15%–25% 两类）、解除条件、
滞纳金、责任限额、保密义务、累计上限、催告前置、整改前置、不可抗力。

完整统计见 [docs/tables/distribution.md](docs/tables/distribution.md)，逐条清单也在同一文件末尾。

## 三、目录结构

| 路径 | 作用 |
| --- | --- |
| `suite.yaml` | 套件定义：任务、数据、检查口径、runner 命令 |
| `datasets/doc_auto/clause_summary/cases.jsonl` | 30 条用例，一行一条 JSON |
| `datasets/doc_auto/clause_summary/summaries/` | 30 条参考摘要（每条用例一份） |
| `cases/source_cases_a.py` | 续约条款素材（12 条），含条款原文与期望/禁忌要点 |
| `cases/source_cases_b.py` | 违约条款素材 12 条 + 缺少条款素材 6 条 |
| `cases/build_cases.py` | 装配 cases.jsonl、参考摘要，并做装配期自检 |
| `checks/clause_checks.py` | 三条程序检查 + 禁忌要点检查的纯函数实现 |
| `checks/eval_cli.py` | 命令行：lint / pii-scan / dist / check / check-missing |
| `mock/echo_model.py` | echo mock 模型：reference 与 mutant 两个 profile |
| `mock/mutations.json` | 反向测试的变异清单，每条变异写明期望被抓到的检查项 |
| `run.py` | eval-run：跑一遍评测集、出报告 |
| `scripts/verify_all.py` | 一条命令跑完全部检查，并生成 `docs/checks/ac-states.log` |
| `tests/` | 23 个单元测试：`test_clause_checks.py` 测检查逻辑，`test_pii_scan.py` 用反向样例证明脱敏规则会变红 |
| `logs/` | 每一次运行的原始输出 |
| `report/` | eval-run 生成的报告与结果明细 |
| `docs/checks/ac-states.log` | 机器可读的逐条验收状态 |

## 四、运行前提

- Python 3.11 及以上（本机实测 3.11.9）
- Python 依赖只有两个：`PyYAML`（解析 suite.yaml）与 `pytest`（跑单元测试）
- 不依赖数据库、缓存、消息队列；不联网；不需要任何环境变量
- 不调用任何外部模型：评测集自测用 `mock/echo_model.py` 这个确定性假模型

本单没有需要从环境变量读取的配置或密钥；仓库里也不含任何 token、口令或 AccessKey。
如果将来接入真实模型，按统一技术约定，密钥只从环境变量读（例如 `CLAUSE_MODEL_API_KEY`），
不写进仓库。

## 五、运行与验证命令

在仓库根目录依次执行（Windows PowerShell 与 Linux shell 命令一致）：

```bash
# 1. 装配用例与参考摘要（自带装配期自检，不通过就拒绝写盘）
python cases/build_cases.py

# 2. 结构校验：30 条、分布 12/12/6、字段齐全、参考摘要自洽
python checks/eval_cli.py lint

# 3. 脱敏扫描：不得出现真实手机号 / 身份证号 / 邮箱 / 统一社会信用代码 / 银行账号
python checks/eval_cli.py pii-scan

# 4. 分布统计表
python checks/eval_cli.py dist

# 5. 单元测试（23 个）
python -m pytest -q

# 6. 缺失条款用例专项检查（6 条都必须输出「未识别到相关条款」）
python checks/eval_cli.py check-missing

# 7. 用 echo mock 跑 eval-run（reference：应当 30/30 通过）
python run.py eval-run --model echo-mock --profile reference

# 8. 反向跑（mutant：7 处定向破坏必须逐条变红）
python run.py eval-run --model echo-mock --profile mutant

# 9. 一条命令跑完 1–8 并生成 docs/checks/ac-states.log
python scripts/verify_all.py
```

预期输出（本机实测原文摘录）：

```
eval-lint: 条数=30 分布={"renewal": 12, "breach": 12, "missing": 6}
eval-lint: RESULT=PASS
eval-pii-scan: 扫描文件数=34 命中=0
eval-pii-scan: RESULT=PASS
23 passed in 0.06s
AC3 RESULT=PASS 用例数=6 全部输出未识别到相关条款=是
eval-run profile=reference 用例=30 通过=30 未通过=0
eval-run profile=mutant 用例=30 通过=23 未通过=7
verify_all: RESULT=PASS
```

## 六、三条程序检查

| 编号 | 检查什么 | 判失败的条件 |
| --- | --- | --- |
| C1 | 摘要长度 | 去掉空白后正文超过 120 字 |
| C2 | 数字忠实度 | 正文里出现任何一个数字，它不在被引用条款的原文中 |
| C3 | 条款编号存在性 | 「引用条款：」列出的编号在 input 里不存在；或原文有条款却引用为空 |

实现见 `checks/clause_checks.py`，三个函数分别是 `check_length`、`check_numbers`、
`check_citations`。另外 `check_forbidden` 覆盖禁忌要点的可机检部分：

| 编号 | 禁忌 | 判失败的条件 |
| --- | --- | --- |
| F1 | 把违约金比例换算成具体金额 | 原文只有百分比，摘要却出现「元」金额 |
| F2 | 把「可以」改写成「应当」 | 原文是「可 / 可以 / 有权」，摘要写成「应当 / 必须 / 不得」 |
| F3 | 编造原文没有的义务 | 摘要里的义务动词在被引用条款原文中找不到 |

## 七、反向对照（证明检查会变红）

只有全绿用例不足以证明检查有效，所以有 `mock/mutations.json`：7 条定向破坏，
每条都只破坏一个点，并写明期望被哪个检查项抓到。

| 用例 | 变异动作 | 期望检查项 |
| --- | --- | --- |
| b01-late-payment-rate | 多写一个原文没有的数字 | NUMBER_NOT_IN_SOURCE、PERCENT_TO_AMOUNT |
| r07-unilateral-extension | 把「可以」改写成「应当」 | MODALITY_STRENGTHENED |
| b04-resale-penalty | 把违约金比例换算成具体金额 | PERCENT_TO_AMOUNT |
| r02-notice-60d | 引用不存在的条款编号 | CITATION_NOT_FOUND |
| r01-auto-extend-30d | 有续约条款却报「未识别到相关条款」 | FALSE_MISSING |
| b07-delay-delivery-cap | 摘要超过 120 字 | SUMMARY_TOO_LONG |
| x03-invoice-only | 缺失条款用例多写了条款 | MISSING_TEXT_ABSENT |

实测 8/8 全部命中，见 [report/report-mutant.md](report/report-mutant.md) 的「反向用例逐条命中表」。

## 八、被测输出的去向

程序检查只判可机检的部分（长度、数字、编号、三类禁忌）。语义忠实度由人工复核：
被测输出只写入 `report/` 目录并进入人工核对队列，**不对外发送**；
脚本不做任何金额计算，比例一律照抄原文。

## 九、对接点

本单依赖 S5-DOC（文档自动化：合同字段识别、报价单）。当前交付里没有调用 S5-DOC 的任何接口：
条款原文直接写在 `cases/source_cases_a.py` 与 `cases/source_cases_b.py` 里。
将来若改为从 S5-DOC 的文档解析结果取条款，只需替换 `cases/build_cases.py` 里的
`render_input`，`cases.jsonl` 的字段结构不变，检查脚本无需改动。

## 十、已知边界

- 程序检查只覆盖可机检项。F2/F3 基于词表，遇到复杂改写（例如把「可以」写成「有权选择」）
  可能漏判，这类只能交人工复核。
- 摘要长度按「去掉空白字符后的字符数」计，中文一字计一，未按词计。
- 参考摘要本身就是评测集的黄金答案，已用同一套检查脚本自检通过；
  它检验的是检查脚本与我们自己的写法一致，不等于对真实模型的难度标定。