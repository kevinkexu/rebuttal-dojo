"""A short sidebar name for one review, the way chat apps title a conversation."""
import re
from llm import chat

SYS = """You name conversations in a sidebar. Each conversation starts with one peer review of a research paper.
Write a title that tells this conversation apart from others: what the paper works on, then its main criticism, joined by " · ".
If the review does not say what the paper works on, give its two main criticisms joined by the word for "and".
Write the title in {lang}. {limit}
Output the title only: no quotes, no final period, no prefix such as "Review of".
Good: {good}
Bad: {bad}"""
LANG = {
    "en": ("English", "At most 6 words.", "Tool-use agent · missing baselines / Graph NAS · unclear framing", "Peer review summary / The paper proposes an agent"),
    "zh": ("Simplified Chinese, worded the way Chinese researchers talk (keep terms such as Agent, benchmark, RAG, DPO and method or dataset names in English)", "At most 18 characters.", "Tool-use Agent · 缺基线 / 图网络架构搜索 · 定位不清", "审稿意见分析 / 审稿人指出了几个问题"),
    "ja": ("Japanese (keep method and dataset names in English)", "At most 20 characters.", "ツール利用エージェント · 比較不足", "レビューの要約"),
}

def title(backend, review, lang="en"):
    name, limit, good, bad = LANG.get(lang, LANG["en"])
    out = chat(backend, [{"role": "system", "content": SYS.format(lang=name, limit=limit, good=good, bad=bad)},
                         {"role": "user", "content": review[:3000]}], max_tokens=60, retries=2) or ""
    line = next((x.strip() for x in out.strip().splitlines() if x.strip()), "")
    line = re.sub(r"^(title|标题)\s*[:：]\s*", "", line, flags=re.I).strip(" \"'“”「」《》*#`").rstrip(".。")
    return line if len(line) <= 60 else ""
