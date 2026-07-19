# Eval Report

Generated from 32 evaluable questions (unanswerable category excluded from retrieval metrics).

## Retrieval Comparison (hit_rate@5, MRR@5)

| Strategy | Hit Rate@5 | MRR@5 | N |
|----------|-----------:|------:|--:|
| dense_only | 0.938 | 0.906 | 32 |
| sparse_only | 0.969 | 0.901 | 32 |
| hybrid | 1.000 | 0.919 | 32 |

### Retrieval by Category

| Category | dense_only hit_rate | sparse_only hit_rate | hybrid hit_rate |
|---|---|---|---|
| ambiguous | 1.000 (n=8) | 1.000 (n=8) | 1.000 (n=8) |
| multi_doc | 0.875 (n=8) | 0.875 (n=8) | 1.000 (n=8) |
| negative_fact | 0.875 (n=8) | 1.000 (n=8) | 1.000 (n=8) |
| simple | 1.000 (n=8) | 1.000 (n=8) | 1.000 (n=8) |

## Generation Metrics (hybrid strategy only)

- **Citation validity rate**: 0.958
- **Unanswerable abstention recall** (correctly said 'I don't know'): 1.000
- **False abstention rate** (incorrectly abstained on an answerable question): 0.031
- **Answer correctness rate** (keyword-based, excludes ambiguous/unanswerable): 0.833

### Per-Question Detail

| ID | Category | Confidence | No-Answer | Correct? | Citations |
|----|----------|-----------:|:---------:|:--------:|-----------|
| s01 | simple | 0.892 | ✓ | ✓ | 2 |
| s02 | simple | 0.892 | ✓ | ✗ | 2 |
| s03 | simple | 0.892 | ✓ | ✓ | 3 |
| s04 | simple | 0.892 | ✓ | ✓ | 1 |
| s05 | simple | 0.892 | ✓ | ✓ | 2 |
| s06 | simple | 0.892 | ✓ | ✓ | 1 |
| s07 | simple | 0.892 | ✓ | ✓ | 1 |
| s08 | simple | 0.892 | ✓ | ✓ | 1 |
| m01 | multi_doc | 0.621 | ✗ | ✗ | 0 |
| m02 | multi_doc | 0.892 | ✓ | ✓ | 2 |
| m03 | multi_doc | 0.890 | ✓ | ✓ | 2 |
| m04 | multi_doc | 0.892 | ✓ | ✓ | 2 |
| m05 | multi_doc | 0.891 | ✓ | ✓ | 4 |
| m06 | multi_doc | 0.881 | ✓ | ✓ | 2 |
| m07 | multi_doc | 0.888 | ✓ | ✓ | 2 |
| m08 | multi_doc | 0.873 | ✓ | ✓ | 3 |
| a01 | ambiguous | 0.887 | ✓ | - | 5 |
| a02 | ambiguous | 0.801 | ✓ | - | 1 |
| a03 | ambiguous | 0.706 | ✓ | - | 4 |
| a04 | ambiguous | 0.801 | ✓ | - | 2 |
| a05 | ambiguous | 0.822 | ✓ | - | 4 |
| a06 | ambiguous | 0.852 | ✓ | - | 3 |
| a07 | ambiguous | 0.892 | ✓ | - | 3 |
| a08 | ambiguous | 0.892 | ✓ | - | 2 |
| n01 | negative_fact | 0.892 | ✓ | ✓ | 1 |
| n02 | negative_fact | 0.492 | ✓ | ✓ | 1 |
| n03 | negative_fact | 0.892 | ✓ | ✓ | 1 |
| n04 | negative_fact | 0.892 | ✓ | ✓ | 1 |
| n05 | negative_fact | 0.892 | ✓ | ✓ | 1 |
| n06 | negative_fact | 0.475 | ✓ | ✗ | 1 |
| n07 | negative_fact | 0.889 | ✓ | ✗ | 3 |
| n08 | negative_fact | 0.892 | ✓ | ✓ | 1 |
| u01 | unanswerable | 0.600 | ✓ | - | 0 |
| u02 | unanswerable | 0.656 | ✓ | - | 0 |
| u03 | unanswerable | 0.652 | ✓ | - | 0 |
| u04 | unanswerable | 0.601 | ✓ | - | 0 |
| u05 | unanswerable | 0.601 | ✓ | - | 0 |
| u06 | unanswerable | 0.690 | ✓ | - | 0 |
| u07 | unanswerable | 0.600 | ✓ | - | 0 |
| u08 | unanswerable | 0.601 | ✓ | - | 0 |

### Citations Flagged as Unsupported (3 found)

| Question ID | Category | Chunk | Score | Claim |
|---|---|---|---:|---|
| a03 | ambiguous | billing_and_plans_0005 | 0.593 | The cost depends on the plan: the Free plan is $0/month [billing_and_plans_0001], the Pro plan is $4... |
| n02 | negative_fact | changelog_0008 | 0.518 | Nexus Cloud does not currently have a native mobile app [changelog_0008], but it is on the public ro... |
| n06 | negative_fact | billing_and_plans_0001 | 0.516 | The Free plan does not come with an uptime SLA [billing_and_plans_0001]. |
