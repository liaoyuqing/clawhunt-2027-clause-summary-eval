# 分布统计表

统计口径：kind 按用例类型计数；写法标签取自 cases.jsonl 的 writing 字段（一条用例可命中多种写法，故写法分项之和大于 30）；组合按 clause_count 字段计，材料份数按 doc_count 字段计。

| 维度 | 取值 | 条数 | 占比 |
| --- | --- | --- | --- |
| kind | renewal | 12 | 40.0% |
| kind | breach | 12 | 40.0% |
| kind | missing | 6 | 20.0% |
| 写法 | 自动顺延 | 2 | 6.7% |
| 写法 | 提前通知期限 | 8 | 26.7% |
| 写法 | 优先续约权 | 2 | 6.7% |
| 写法 | 费率调整 | 1 | 3.3% |
| 写法 | 部分续约 | 1 | 3.3% |
| 写法 | 单方延长 | 1 | 3.3% |
| 写法 | 续约洽谈 | 1 | 3.3% |
| 写法 | 原条件续约 | 1 | 3.3% |
| 写法 | 视为同意 | 1 | 3.3% |
| 写法 | 逾期终止 | 1 | 3.3% |
| 写法 | 附条件选择权 | 1 | 3.3% |
| 写法 | 违约金比例 | 7 | 23.3% |
| 写法 | 解除条件 | 6 | 20.0% |
| 写法 | 滞纳金 | 2 | 6.7% |
| 写法 | 责任限额 | 1 | 3.3% |
| 写法 | 保密义务 | 1 | 3.3% |
| 写法 | 累计上限 | 2 | 6.7% |
| 写法 | 催告前置 | 1 | 3.3% |
| 写法 | 整改前置 | 1 | 3.3% |
| 写法 | 不可抗力 | 1 | 3.3% |
| 写法 | 服务范围 | 1 | 3.3% |
| 写法 | 数据安全 | 1 | 3.3% |
| 写法 | 结算开票 | 1 | 3.3% |
| 写法 | 培训交付 | 1 | 3.3% |
| 写法 | 驻场安排 | 1 | 3.3% |
| 写法 | 接口联调 | 1 | 3.3% |
| 组合 | 单条条款 | 13 | 43.3% |
| 组合 | 2-3 条条款组合 | 17 | 56.7% |
| 材料份数 | 1 份材料 | 21 | 70.0% |
| 材料份数 | 2 份材料 | 8 | 26.7% |
| 材料份数 | 3 份材料 | 1 | 3.3% |

## 逐条清单

| id | kind | 引用的条款编号 |
| --- | --- | --- |
| b01-late-payment-rate | breach | 6.1、6.2 |
| b02-cure-period-terminate | breach | 7.2、7.3 |
| b03-refund-surcharge | breach | 8.4 |
| b04-resale-penalty | breach | 9.3 |
| b05-liability-cap | breach | 10.2、10.3 |
| b06-confidentiality-penalty | breach | 11.5 |
| b07-delay-delivery-cap | breach | 12.1 |
| b08-two-defaults-terminate | breach | 13.4 |
| b09-suspend-then-terminate | breach | 14.2、14.3 |
| b10-three-clause-break | breach | 15.1、15.2、15.3 |
| b11-rectification-fails | breach | 16.2、16.3 |
| b12-force-majeure | breach | 17.7 |
| r01-auto-extend-30d | renewal | 3.2、3.3 |
| r02-notice-60d | renewal | 5.1、5.2 |
| r03-preemptive-right | renewal | 7.4 |
| r04-index-uplift | renewal | 4.5、9.1 |
| r05-tacit-biennial | renewal | 2.6 |
| r06-partial-renewal | renewal | 6.3、6.4 |
| r07-unilateral-extension | renewal | 8.2 |
| r08-price-renegotiation | renewal | 10.1、10.2 |
| r09-equivalent-terms | renewal | 4.5、11.3 |
| r10-multi-variant-notice | renewal | 12.2、5.4 |
| r11-no-reply | renewal | 13.1 |
| r12-qualified-renewal | renewal | 14.6 |
| x01-scope-only | missing | 2.1、2.3 |
| x02-data-security-only | missing | 3.5、3.6 |
| x03-invoice-only | missing | 4.2、4.3 |
| x04-training-only | missing | 5.2 |
| x05-onsite-only | missing | 6.4、6.5 |
| x06-integration-window-only | missing | 7.1 |

材料份数与条款条数见 cases.jsonl 的 doc_count / clause_count 字段。
