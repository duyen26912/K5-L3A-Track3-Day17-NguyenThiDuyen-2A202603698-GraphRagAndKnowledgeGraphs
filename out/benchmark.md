# Benchmark results

25 questions · generator = MODEL_STRONG (`gpt-4o`) · judge = same model, judge cost excluded

prices (USD per 1M tokens in / out, as recorded per row): strong 2.5 / 10 · fast 0.15 / 0.6

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 18% | 0% | 2.10 | 1.0 | 52 / 79 | 0.0009 | 0 |
| flat | 86% | 93% | 1.54 | 1.0 | 1005 / 61 | 0.0031 | 0 |
| agentic | 92% | 92% | 2.55 | 2.2 | 1760 / 85 | 0.0026 | 0 |
| wiki | 38% | 83% | 1.06 | 1.0 | 967 / 26 | 0.0027 | 0 |
| graph | 84% | 71% | 1.71 | 1.0 | 2510 / 51 | 0.0068 | 0 |
| hybrid | 90% | 96% | 1.85 | 1.0 | 2700 / 58 | 0.0073 | 0 |

## Accuracy by question type

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 25% | 75% | 100% | 0% | 50% | 75% |
| conflict (n=1) | 0% | 50% | 50% | 50% | 50% | 50% |
| cross_component (n=3) | 33% | 67% | 67% | 33% | 100% | 100% |
| multi_hop (n=4) | 12% | 88% | 100% | 50% | 88% | 75% |
| single_hop (n=13) | 19% | 92% | 96% | 31% | 85% | 96% |
| unanswerable (n=2) | 0% | 100% | 100% | 100% | 100% | 100% |

## One-off indexing cost

| index | LLM calls | tokens in / out | LLM time (s) | cost (USD) |
|---|---|---|---|---|
| wiki | 22 | 52820 / 11128 | 96.1 | 0.2433 |
| graph | 100 | 106242 / 62059 | 686.2 | 0.8862 |

## Per-question scores

| id | type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|---|
| q01 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q02 | single_hop | 0.0 | 0.5 | 1.0 | 0.5 | 0.5 | 1.0 |
| q03 | single_hop | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q04 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q05 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q06 | multi_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |
| q07 | aggregation | 0.0 | 0.5 | 1.0 | 0.0 | 0.0 | 0.5 |
| q08 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q09 | cross_component | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q10 | cross_component | 1.0 | 0.0 | 0.0 | 0.0 | 1.0 | 1.0 |
| q11 | conflict | 0.0 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 |
| q12 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 0.5 | 1.0 |
| q13 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q14 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q15 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q16 | single_hop | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q17 | multi_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q18 | multi_hop | 0.0 | 0.5 | 1.0 | 0.5 | 0.5 | 1.0 |
| q19 | single_hop | 0.5 | 0.5 | 0.5 | 0.0 | 0.0 | 0.5 |
| q20 | single_hop | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q21 | aggregation | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q22 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q23 | multi_hop | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q24 | unanswerable | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q25 | unanswerable | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

Prices come from PRICE_* in .env at run time (placeholders unless you set them); indexing cost is priced when the index is built. Latency = max(wall time, recorded LLM time): cache hits replay the original call latency.
