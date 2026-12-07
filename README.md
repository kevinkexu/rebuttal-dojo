<p align="center">
  <img src="web/public/logo.png" width="104" alt="Rebuttal Dojo logo">
</p>

<h1 align="center">Rebuttal Dojo</h1>

<p align="center">
  <b>An interactive agentic system for precedent-grounded rebuttal verification.</b><br>
  Rehearse your rebuttal before the reviewers read it, with real precedents from 24,287 accepted papers.
</p>

<p align="center">
  <a href="https://kevinkexu.github.io/rebuttal-dojo/"><img src="https://img.shields.io/badge/Project-Page-5b4ce6?style=for-the-badge&logo=githubpages&logoColor=white" alt="Project page"></a>
  <a href="https://xxxxxxk-rebuttal-dojo.hf.space"><img src="https://img.shields.io/badge/Demo-Hugging%20Face%20Space-ffb000?style=for-the-badge&logo=huggingface&logoColor=white" alt="Online demo"></a>
  <a href="https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo"><img src="https://img.shields.io/badge/Dataset-365k%20precedents-4f6bed?style=for-the-badge&logo=huggingface&logoColor=white" alt="Dataset"></a>
  <img src="https://img.shields.io/badge/Paper-coming%20soon-9aa3b2?style=for-the-badge&logo=arxiv&logoColor=white" alt="Paper coming soon">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2ea44f?style=for-the-badge" alt="MIT license"></a>
</p>

<p align="center">
  <img src="docs/assets/poster.jpg" width="960" alt="A review and a draft on the left, response verification and precedents on the right">
</p>

Paste a reviewer's comment and your draft reply. Rebuttal Dojo shows how other authors answered similar concerns, how the reviewers responded to them, and what your draft has not answered yet. It never writes the reply for you.

## What you get

| | |
|---|---|
| **Concern Extraction** | The review is split into its separate concerns, each highlighted in the text. |
| **Precedent Retrieval** | For each concern, how authors of accepted papers answered a similar one, and whether the reviewer raised the score. |
| **Response Verification** | Each concern is marked addressed, partial or unaddressed, with the sentence of your draft that answers it. |
| **Coverage gaps** | What is still missing. Revise the draft and compare the versions. |
| **Multi-Agent Review Simulation** | Rigor, responsiveness and contribution reviewers react to your draft, and a meta-reviewer sums up. |

```mermaid
flowchart LR
  R[Review] --> E[Concern Extraction] --> P[Precedent Retrieval]
  P --> V[Response Verification] --> S[Review Simulation]
  D[Your draft] --> V
  L[(365,776 precedents)] --> P
  V -. revise .-> D
```

## Try it online

1. Open the **[demo](https://xxxxxxk-rebuttal-dojo.hf.space)**.
2. Click **API key** and paste your own [OpenRouter key](https://openrouter.ai/keys). It stays in your browser and is sent only with your requests. The app does not store or log it.
3. Pick a sample or paste your review and draft, then send.

A run with DeepSeek-V4.1-Flash costs about a tenth of a US cent. After a quiet period the demo needs a minute or two to wake up.

## Run it yourself

```bash
git clone https://github.com/kevinkexu/rebuttal-dojo.git
cd rebuttal-dojo
pip install -r requirements.txt
hf download xxxxxxk/rebuttal-dojo --repo-type dataset --local-dir exp   # about 1.1 GB

python dojo/retr_server.py --port 8765 &                                # retrieval service
cp dojo/presets.example.json dojo/presets.json
export OPENROUTER_API_KEY=...                                           # or any other provider, or a local model
RD_RETR_URL=http://127.0.0.1:8765 python dojo/server.py --port 8501
```

Open http://localhost:8501. A GPU makes retrieval fast. Without one, set `RD_DEVICE=cpu` for the retrieval service, which then skips the reranker. The built page is committed in `web/dist/`, so Node is not needed.

**Any model.** Every model is reached through the OpenAI chat-completions format. In the model picker, open the endpoint form and enter a base URL and key for OpenAI, OpenRouter, vLLM, SGLang, Ollama or LM Studio. With a local model, your review never leaves your machine.

**Your own method.** The pipeline is a chain of replaceable modules. See [MODULES.md](MODULES.md).

## Reproduce the experiments

The evaluation sets and the judge labels are in the [dataset](https://huggingface.co/datasets/xxxxxxk/rebuttal-dojo).

| Script | Purpose |
|---|---|
| `dojo/prep_index.py`, `prep_test.py`, `postprep.py` | Build the library and the time-split test sets from public OpenReview discussions |
| `dojo/retrieve.py` | BM25, BGE-M3, rank fusion and cross-encoder reranking |
| `dojo/judge.py`, `metrics.py` | Relevance judging and metrics |
| `dojo/judge_check.py`, `check_baselines.py` | Evaluation of response verification |
| `dojo/agents.py`, `predict.py` | Reviewer agents, meta-reviewer and prediction setups |
| `dojo/train_encoder.py`, `baselines2.py` | Supervised baselines |
| `dojo/eval_steps.py`, `sens2.py` | Single pipeline steps and sensitivity to the draft |

The front end in `web/` is a React and Vite app. Rebuild it with `cd web && npm install && npx vite build`.

## Responsible use

Rebuttal Dojo is a practice tool. Simulated reactions are not predictions of what your reviewers or area chair will decide. Check your venue's policy before sending review text to a model provider, and use a local model if it must stay on your machine.

## Citation

The paper is coming soon. A BibTeX entry will be added here.

## License

The code is released under the [MIT license](LICENSE). The data is released under CC BY 4.0, the license of the public OpenReview discussions it comes from. The glass components in `web/src/components/liquid-glass/` are third-party MIT code, see [web/LICENSE-liquid-glass](web/LICENSE-liquid-glass).
