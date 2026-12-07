"""Is a quoted passage really in the reply? Models drop LaTeX or markdown marks and shorten with an ellipsis, so the match ignores
everything but letters and digits, takes each piece around an ellipsis on its own, and accepts a long enough unbroken run of words."""
import re, difflib

def _words(s): return re.findall(r"[^\W_]+", str(s).lower())

def found(quote, text, share=0.6, min_words=4):
    q, t = _words(quote), _words(text)
    if len(q) < 2 or len("".join(q)) < 8: return False
    flat = " " + " ".join(t) + " "
    pieces = [_words(x) for x in re.split(r"\.\.\.|…|\[\.+\]", str(quote))]
    pieces = [p for p in pieces if len(p) >= min_words] or [q]
    if all(" " + " ".join(p) + " " in flat for p in pieces): return True
    m = difflib.SequenceMatcher(None, q, t, autojunk=False).find_longest_match(0, len(q), 0, len(t))
    return m.size >= min_words and m.size >= share * len(q)
