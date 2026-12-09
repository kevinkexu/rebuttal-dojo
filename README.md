<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner_dark.png">
    <img src="assets/banner_light.png" width="600" alt="Rebuttal Dojo: Verification and Rehearsal with 365K Real Reviewer Concerns">
  </picture>
</p>

<p align="center">
  <b><a href="https://kevinkexu.github.io">Ke Xu</a> &nbsp; <a href="https://wuizakaseiyo.github.io/">Yuxuan Huang</a> &nbsp; <a href="https://mengfn.github.io/">Meng Fang</a></b><br>
  University of Liverpool
</p>

<p align="center">
  Paste a review and your draft reply. See how authors of accepted papers answered the same concerns,
  and what your draft has not answered yet. It never writes the reply for you.
</p>

<p align="center">
  <a href="https://kevinkexu.github.io/rebuttal-dojo/"><b>Project page</b></a> &nbsp;·&nbsp;
  <a href="https://kevinkexu.github.io/rebuttal-dojo/#video"><b>2-minute video</b></a> &nbsp;·&nbsp;
  <a href="https://xxxxxxk-rebuttal-dojo.hf.space"><b>Live demo</b></a> &nbsp;·&nbsp;
  <a href="https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo"><b>Dataset</b></a> &nbsp;·&nbsp;
  Paper&nbsp;(coming&nbsp;soon)
</p>

<p align="center">
  <a href="https://xxxxxxk-rebuttal-dojo.hf.space"><img src="assets/demo.webp" width="100%" alt="Screen recording of the web app: a review and a draft on the left, response verification and precedents on the right"></a>
</p>

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/system_dark.png">
    <img src="assets/system.png" width="100%" alt="Concern extraction, precedent retrieval, response verification and multi-agent review simulation on one sample review">
  </picture>
</p>

1. **Concern Extraction.** The review is decomposed into atomic concerns, each tied to the exact words that state it.
2. **Precedent Retrieval.** For each concern, sparse and dense search over 365,776 records from 24,287 accepted papers returns how other authors replied and whether the reviewer then raised the score.
3. **Response Verification.** A verifier checks the draft concern by concern, quotes the passage that answers it, and names the coverage gaps.
4. **Multi-Agent Review Simulation.** Rigor, responsiveness and contribution reviewers react to the draft, and a meta-reviewer sums up.

## Try it online

1. Open the [live demo](https://xxxxxxk-rebuttal-dojo.hf.space).
2. Click **API key** and paste your own [OpenRouter key](https://openrouter.ai/keys). It stays in your browser, is sent only with your requests, and is not stored or logged.
3. Pick a sample or paste your own review and draft, then send.

A run with DeepSeek-V4.1-Flash takes about 9 seconds and costs about a tenth of a US cent. After a quiet period the demo needs a minute or two to wake up.

## Run it yourself

```bash
git clone https://github.com/kevinkexu/rebuttal-dojo.git
cd rebuttal-dojo
pip install -r requirements.txt

# the precedent library, about 1.1 GB
hf download xxxxxxk/rebuttal-dojo --repo-type dataset --local-dir exp

# the retrieval service
python dojo/retr_server.py --port 8765 &

# the web app, with any provider's key or a local model
cp dojo/presets.example.json dojo/presets.json
export OPENROUTER_API_KEY=...
RD_RETR_URL=http://127.0.0.1:8765 python dojo/server.py --port 8501
```

Open http://localhost:8501. The built front end is committed in `web/dist/`, so Node is not needed.

- **Without a GPU,** set `RD_DEVICE=cpu` for the retrieval service. It then skips the reranker.
- **Any model.** Every model is reached through the OpenAI chat-completions format. In the model picker, enter a base URL and key for OpenAI, OpenRouter, vLLM, SGLang, Ollama or LM Studio. With a local model, your review never leaves your machine.
- **Your own method.** Each stage is a replaceable module. See [MODULES.md](MODULES.md).

## Results

Test reviews come from ICLR 2026 and NeurIPS 2026, newer than every precedent in the library. All values are in percent.

| Task | Method | ICLR | NeurIPS |
|:---|:---|---:|---:|
| Retrieval | BM25 | 66.7 | 66.9 |
| | BGE-M3 | 72.4 | 70.7 |
| | **Rebuttal Dojo** | **75.5** | **75.2** |
| Verification | Zero-shot prompt | 73.6 | 74.8 |
| | 3-shot prompt | 72.6 | 72.6 |
| | **Rebuttal Dojo** | **75.2** | **76.0** |

Precedent retrieval is scored by nDCG@5, and response verification by accuracy on 2,153 concerns.

## Reproduce the experiments

The library, the test sets and the judge labels are in the [dataset](https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo). Download it into `exp/` as above, or point `DOJO_ROOT` at it.

| Scripts in `experiments/` | What they do |
|:---|:---|
| `prep_index.py`, `prep_test.py`, `postprep.py` | Build the library and the time-split test sets from public OpenReview discussions |
| `judge.py`, `metrics.py` | Relevance judging and metrics for precedent retrieval |
| `judge_check.py`, `check_baselines.py`, `check_dev.py` | Response verification and its baselines |
| `eval_steps.py` | Single steps of the pipeline |
| `predict.py`, `score_baselines.py`, `louis_features.py`, `train_encoder.py` | Score-change prediction and its baselines |
| `sensitivity.py`, `sensitivity_score.py` | Sensitivity to the content of the draft |
| `tables.py` | Tables of the paper |

The judge in `judge_check.py` and `eval_steps.py` was called through a local Codex wrapper that is not part of this repository. Its labels are in the dataset.

## Repository layout

- `dojo/` is the system: web server, pipeline stages, retrieval and model access.
- `web/` is the React front end, with the built page in `web/dist/`.
- `experiments/` holds data preparation, evaluation and baselines.
- `deploy/` publishes the Hugging Face Space and dataset.
- `docs/` is the project page.

## Responsible use

Rebuttal Dojo is a practice tool. Simulated reactions are not predictions of what your reviewers or area chair will decide. Check your venue's policy before sending review text to a model provider, and use a local model if it must stay on your machine.

## License

The code is released under the [MIT license](LICENSE). The data is released under CC BY 4.0, the license of the public OpenReview discussions it comes from. The glass components in `web/src/components/liquid-glass/` are third-party MIT code, see [web/LICENSE-liquid-glass](web/LICENSE-liquid-glass).
