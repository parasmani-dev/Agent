"""Nishanth owns structured extraction and the future LLM adapter."""
from research_agent.models import Claim, Document, Summary

FIELDS = ("problem", "method", "dataset", "result", "conditions", "limitations")


def summarize_paper(document: Document) -> Summary:
    """Read explicit labels in synthetic fixtures. This is not an AI summarizer.

    Real papers need an extraction adapter that validates model output against
    the supplied document passages. Refuse unsupported input until it exists.
    """
    if document.source_kind != "synthetic_full_text" or not document.paper.is_demo:
        raise NotImplementedError("Real-paper summarization needs the LLM extraction adapter.")
    claims = []
    for field in FIELDS:
        matches = [(p, line[len(field) + 1:].strip())
                   for p in document.passages for line in p.text.splitlines()
                   if line.lower().startswith(field + ":")]
        if matches:
            claims.append(Claim(field, " ".join(v for _, v in matches),
                                tuple(dict.fromkeys(p for p, _ in matches))))
        else:
            claims.append(Claim(field, "Not reported", ()))
    return Summary(document.paper, document.source_kind, tuple(claims))
