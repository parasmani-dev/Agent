"""Reproducible live extraction; run with python -m scripts.extract_pdf --help.

Metadata is supplied by the reviewer, never generated. Outputs default to an
ignored directory and retain the coverage/validation report alongside Summary.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path

from research_agent.extraction import summarize_document
from research_agent.llm import GroqClient
from research_agent.models import Paper
from research_agent.reader import read_pdf


def load_config(path: Path | None) -> dict[str, str]:
    """Read only provider settings; no shell evaluation or secret logging."""
    config = dict(os.environ)
    if path is not None:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            if name.strip() in ("LLM_PROVIDER", "GROQ_API_KEY", "GROQ_MODEL", "GROQ_REASONING_EFFORT"):
                config[name.strip()] = value.strip().strip("\"'")
    return config


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("metadata", type=Path, help="JSON object using the shared Paper fields")
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--output", type=Path, default=Path("output/extraction-audit.json"))
    parser.add_argument("--max-chars", type=int, default=12000)
    parser.add_argument("--max-chunks", type=int, default=6)
    args = parser.parse_args(argv)
    record = json.loads(args.metadata.read_text(encoding="utf-8"))
    record["authors"] = tuple(record["authors"])
    paper = Paper(**record)
    client = GroqClient.from_env(load_config(args.env_file))
    document = read_pdf(args.pdf, paper)
    result = summarize_document(document, client, max_chars=args.max_chars, max_chunks=args.max_chunks)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(asdict(result), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved Summary and review report to {args.output}. "
          f"Model calls: {result.report.model_calls}; HTTP requests: {result.report.provider_requests}; "
          f"rejected items: {len(result.report.rejected)}. Human source audit required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
