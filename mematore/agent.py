"""Pick the best template(s) among the candidates found by the vector search.

The LLM is a plain function `complete(system, user) -> str`, so the agent does not depend on
a provider: pass a wrapper around OpenAI, Anthropic or anything else.
"""
import json
import re

SYSTEM = """You help someone find the right meme template for what they ask, in Italian.
You get the request and a numbered list of candidate templates (name, description, when to use it).
Choose the templates that fit best, best first, at most {n}. Judge by what the template is for and
what it shows, not by words that merely overlap. If none fits, return an empty list.
Answer only with JSON: {{"picks": [{{"id": <number>, "why": "<one short sentence in Italian>"}}]}}"""


def _format(query, candidates):
    lines = [f"Request: {query}", "", "Candidates:"]
    for i, (t, _) in enumerate(candidates, 1):
        lines.append(f"{i}. {t.name} - {t.description} Use: {t.usage}")
    return "\n".join(lines)


def rerank(query, candidates, complete, n=3):
    """candidates: [(Template, score)] from Index.search. Returns [(Template, why)]."""
    raw = complete(SYSTEM.format(n=n), _format(query, candidates))
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        picks = json.loads(m.group(0))["picks"] if m else []
    except (ValueError, KeyError, TypeError):
        picks = []
    out = []
    for p in picks:
        try:
            i = int(p["id"]) - 1
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= i < len(candidates) and candidates[i][0] not in [t for t, _ in out]:
            out.append((candidates[i][0], p.get("why", "")))
    return out[:n]


def find(index, query, complete=None, n=3, candidates=10, mode="vector"):
    """Full search: vector candidates, then (if an LLM is given) the final choice."""
    cands = index.search(query, k=candidates, mode=mode)
    if complete is None:
        return [(t, f"score {s:.2f}") for t, s in cands[:n]]
    return rerank(query, cands, complete, n)
