---
license: cc-by-4.0
language:
- en
pretty_name: Rebuttal Dojo
task_categories:
- text-retrieval
- text-classification
tags:
- peer-review
- rebuttal
- openreview
size_categories:
- 100K<n<1M
configs:
- config_name: library
  data_files: data/index_units.jsonl
- config_name: test
  data_files:
  - split: t1
    path: data/test_T1.jsonl
  - split: t2
    path: data/test_T2.jsonl
  - split: dev
    path: data/test_DEV.jsonl
- config_name: train
  data_files: data/test_TRAIN.jsonl
---

# Rebuttal Dojo data

The precedent library and evaluation sets behind **Rebuttal Dojo**, an interactive agentic system for precedent-grounded rebuttal verification, by Ke Xu, Yuxuan Huang and Meng Fang at the University of Liverpool. The paper is coming soon.

[Project page](https://kevinkexu.github.io/rebuttal-dojo/) · [2-minute video](https://kevinkexu.github.io/rebuttal-dojo/#video) · [Live demo](https://xxxxxxk-rebuttal-dojo.hf.space) · [Code](https://github.com/kevinkexu/rebuttal-dojo)

![Concern extraction, precedent retrieval, response verification and multi-agent review simulation on one sample review](https://raw.githubusercontent.com/kevinkexu/rebuttal-dojo/main/assets/system.png)

## What is inside

| File | Content |
|---|---|
| `data/index_units.jsonl` | 365,776 precedents from 24,287 accepted papers: ICLR 2023–2025, ICML 2025, NeurIPS 2023–2025 and NeurIPS Datasets and Benchmarks 2024–2025. One record is one concern of one reviewer, with how the authors answered it and what the reviewer did next. |
| `emb_units_bge-m3.npy` | BGE-M3 embeddings of the library, in the same order, with the checksum file the retriever verifies. |
| `data/test_T1.jsonl` | 700 reviewer discussions from ICLR 2026, later than everything in the library. |
| `data/test_T2.jsonl` | 700 reviewer discussions from NeurIPS 2026, also later than the library. |
| `data/test_DEV.jsonl`, `data/test_TRAIN.jsonl` | Development and training discussions from ICLR and NeurIPS 2025. |
| `judge/` | LLM relevance judgments for precedent search, and the concern type of each T2 query. |
| `judge_check/` | The pool and LLM judge labels for checking whether a draft answers each concern. |
| `eval_steps/` | Items and judgments for the single steps of the pipeline: concern parsing, library labels and gaps. |

The fields `concern`, `response`, `type`, `strategies`, `outcome` and `convinced` in the library were extracted from the discussions by a language model. They are summaries and labels, not quotations, and some are wrong. Every record carries the paper id, so the original discussion is at `https://openreview.net/forum?id=<paper>`.

## Use it with the code

The layout matches the folder the code reads:

```bash
hf download xxxxxxk/rebuttal-dojo --repo-type dataset --local-dir exp
```

## Source and license

The reviews, author replies and discussions were written by their authors and are public on [OpenReview](https://openreview.net). OpenReview's [Terms of Use](https://openreview.net/legal/terms) release reviews and comments under CC BY 4.0, and this dataset, including the labels we derived, is released under the same license. Paper PDFs are not included.

The data is meant for research on peer review and for helping authors prepare their own replies. Please do not use it to identify anonymous reviewers or to judge individuals. If you wrote one of these texts and want it removed, open a discussion in the Community tab.
