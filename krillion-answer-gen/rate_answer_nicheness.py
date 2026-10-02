"""Assign nicheness scores to generated answer lists with Ollama.

The public :func:`rate_answers` function accepts the list returned by
``generate_lists.py``.  The command-line interface accepts a JSON array from a
file or stdin and prints the combined answer-to-score mapping as JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_PROMPT = (
    "Question: <insert question here>\nFor each of the following answers, "
    "rate them with a nicheness as an "
    "answer from 0 to 4, where 0 is the most common and 4 is the most. "
    "Ensure the distribution is such that 0 is for the couple most common answers, " 
    "1, and 2 are the most common classifications for normal and cooler answers respectively, and "
    "3 is only for things which are super niche, and 4 is reserved for only 1 "
    "or 2 things which are the MOST niche. Respond with a JSON where the key "
    "is the answer and the value is the number: <insert list of answers here>"
)
DEFAULT_OLLAMA_URL = "http://localhost:11434/api/generate"
DEFAULT_MODEL = "qwen3.5"
DEFAULT_BATCH_SIZE = 50
PROMPT_PLACEHOLDER = "<insert list of answers here>"
QUESTION_PLACEHOLDER = "<insert question here>"


def _prompt_for_batch(prompt: str, question: str, answers: list[str]) -> str:
    answer_json = json.dumps(answers, ensure_ascii=False)
    prompt = prompt.replace(QUESTION_PLACEHOLDER, question).replace(
        "{question}", question
    )
    if PROMPT_PLACEHOLDER in prompt:
        return prompt.replace(PROMPT_PLACEHOLDER, answer_json)
    if "{answers}" in prompt:
        return prompt.replace("{answers}", answer_json)
    return f"{prompt}\n\nAnswers:\n{answer_json}"


def _parse_scores(raw_response: str, batch: list[str]) -> dict[str, int]:
    try:
        parsed: Any = json.loads(raw_response)
    except json.JSONDecodeError as error:
        raise ValueError("Ollama returned invalid JSON") from error

    if not isinstance(parsed, dict):
        raise ValueError("Ollama response must be a JSON object")

    batch_set = set(batch)
    scores: dict[str, int] = {}
    for answer, score in parsed.items():
        if answer not in batch_set:
            raise ValueError(f"Ollama returned an answer not in the batch: {answer!r}")
        if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 4:
            raise ValueError(f"Invalid nicheness score for {answer!r}: {score!r}")
        scores[answer] = score

    missing = [answer for answer in batch if answer not in scores]
    if missing:
        raise ValueError(f"Ollama omitted answers from the batch: {missing!r}")
    return scores


def _call_ollama(
    prompt: str,
    model: str,
    ollama_url: str,
    timeout: float,
    opener: Callable[..., Any] = urlopen,
) -> str:
    payload = json.dumps(
        {"model": model, "prompt": prompt, "stream": False, "format": "json"}
    ).encode("utf-8")
    request = Request(
        ollama_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener(request, timeout=timeout) as response:
            response_data = json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"Ollama returned HTTP {error.code}") from error
    except URLError as error:
        raise RuntimeError(f"Could not connect to Ollama at {ollama_url}") from error

    generated = response_data.get("response") if isinstance(response_data, dict) else None
    if not isinstance(generated, str):
        raise ValueError("Ollama response did not contain a string 'response' field")
    return generated


def rate_answers(
    answers: Iterable[str],
    *,
    question: str = "",
    prompt: str = DEFAULT_PROMPT,
    batch_size: int = DEFAULT_BATCH_SIZE,
    model: str = DEFAULT_MODEL,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    timeout: float = 120.0,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, int]:
    """Return Ollama nicheness scores for every answer in ``answers``.

    ``prompt`` may contain ``<insert question here>`` or ``{question}`` for
    the question, and either ``<insert list of answers here>`` or ``{answers}``
    for the answer batch. When the answer placeholder is absent, the JSON
    batch is appended.
    """

    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    if timeout <= 0:
        raise ValueError("timeout must be greater than 0")

    unique_answers = list(dict.fromkeys(answers))
    if any(not isinstance(answer, str) or not answer for answer in unique_answers):
        raise ValueError("answers must contain non-empty strings")

    scores: dict[str, int] = {}
    for start in range(0, len(unique_answers), batch_size):
        batch = unique_answers[start : start + batch_size]
        response = _call_ollama(
            _prompt_for_batch(prompt, question, batch), model, ollama_url, timeout, opener
        )
        scores.update(_parse_scores(response, batch))
    return scores


def _read_answers(path: str) -> list[str]:
    source = Path(path).open(encoding="utf-8") if path != "-" else None
    try:
        value = json.load(source or sys.stdin)
    finally:
        if source is not None:
            source.close()
    if not isinstance(value, list) or any(not isinstance(answer, str) for answer in value):
        raise ValueError("input must be a JSON array of strings")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON array file, or '-' to read from stdin")
    parser.add_argument("--question", default="")
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()

    scores = rate_answers(
        _read_answers(args.input),
        question=args.question,
        prompt=args.prompt,
        batch_size=args.batch_size,
        model=args.model,
        ollama_url=args.ollama_url,
        timeout=args.timeout,
    )
    print(json.dumps(scores, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()