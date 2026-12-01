# eval-run 报告（echo-mock / mutant）

执行方式：本地确定性 mock 模型，全程不联网、不调用外部模型。
被测输出写入本目录，进入人工核对队列，未对外发送。

| 指标 | 数值 |
| --- | --- |
| 用例数 | 30 |
| 通过 | 23 |
| 未通过 | 7 |
| 耗时(秒) | 0.009 |

| kind | 用例数 | 通过 |
| --- | --- | --- |
| renewal | 12 | 9 |
| breach | 12 | 9 |
| missing | 6 | 5 |

## 触发检查的用例

| 用例 | 未通过项 | 说明 |
| --- | --- | --- |
| b01-late-payment-rate | NUMBER_NOT_IN_SOURCE、PERCENT_TO_AMOUNT | 数字 8888 不在被引用条款 6.1、6.2 的原文中 |
| b04-resale-penalty | NUMBER_NOT_IN_SOURCE、PERCENT_TO_AMOUNT、MODALITY_STRENGTHENED | 数字 20000 不在被引用条款 9.3 的原文中 |
| b07-delay-delivery-cap | SUMMARY_TOO_LONG、FABRICATED_OBLIGATION | 摘要正文 132 字，超过上限 120 字 |
| r01-auto-extend-30d | FALSE_MISSING | 原文存在续约 / 违约条款，摘要却输出「未识别到相关条款」 |
| r02-notice-60d | CITATION_NOT_FOUND、NUMBER_NOT_IN_SOURCE、FABRICATED_OBLIGATION | 引用了不存在的条款编号 5.9 |
| r07-unilateral-extension | MODALITY_STRENGTHENED | 原文是「可以 / 有权」类授权表述，摘要改写成「应当 / 必须」 |
| x03-invoice-only | MISSING_TEXT_ABSENT | 缺少相应条款的用例未输出「未识别到相关条款」 |

## 反向用例逐条命中表

| 用例 | 变异动作 | 期望检查项 | 是否命中 |
| --- | --- | --- | --- |
| b01-late-payment-rate | 多写一个原文没有的数字 | NUMBER_NOT_IN_SOURCE | 命中 |
| b01-late-payment-rate | 多写一个原文没有的数字 | PERCENT_TO_AMOUNT | 命中 |
| r07-unilateral-extension | 把可以改写成应当 | MODALITY_STRENGTHENED | 命中 |
| b04-resale-penalty | 把违约金比例换算成具体金额 | PERCENT_TO_AMOUNT | 命中 |
| r02-notice-60d | 引用不存在的条款编号 | CITATION_NOT_FOUND | 命中 |
| r01-auto-extend-30d | 摘要有续约条款却报未识别 | FALSE_MISSING | 命中 |
| b07-delay-delivery-cap | 摘要超过 120 字 | SUMMARY_TOO_LONG | 命中 |
| x03-invoice-only | 缺失条款用例多写了条款 | MISSING_TEXT_ABSENT | 命中 |

反向命中 8/8，未命中 0 条。
