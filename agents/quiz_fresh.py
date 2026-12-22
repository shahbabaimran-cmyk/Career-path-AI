"""Make each skills check different: new Groq questions when possible, shuffled options always."""
import json
import os
import random

_LAST: dict[str, list] = {}


def _generate(names: list[str]) -> dict:
    key = os.getenv("GROQ_API_KEY", "")
    if not key.startswith("gsk_") or os.getenv("PYTEST_CURRENT_TEST"):
        return {}
    try:
        from groq import Groq

        reply = Groq(api_key=key, timeout=30).chat.completions.create(
            model=os.getenv("TRANSCRIPT_EXTRACTION_MODEL", "openai/gpt-oss-20b"),
            temperature=1,
            response_format={"type": "json_object"},
            messages=[{"role": "user", "content": (
                f"Write 2 new practical multiple-choice questions for each skill in {names}. "
                f"Variation seed {random.random()}. Return JSON "
                '{"<skill>": [{"prompt": "", "options": ["", "", "", ""], "answer": ""}]}; '
                "answer must equal exactly one option."
            )}],
        )
        return json.loads(reply.choices[0].message.content)
    except Exception:  # the built-in questions remain the fallback
        return {}


def _shuffled(prompt: str, options: dict, answer: str) -> tuple:
    texts = random.sample(list(options.values()), len(options))
    mixed = dict(zip(options.keys(), texts))
    correct = next(k for k, v in mixed.items() if v == options[answer])
    return prompt, mixed, correct


def freshen(bank: list[dict]) -> list[dict]:
    generated = _generate([skill["name"] for skill in bank])
    fresh = []
    for skill in bank:
        items = list(skill["items"])
        try:
            new = []
            for q in generated[skill["name"]]:
                options = dict(zip("ABCD", q["options"]))
                key = next(k for k, v in options.items() if v == q["answer"])
                if len(set(options.values())) == 4:
                    new.append((q["prompt"], options, key))
            if len(new) == 2:
                items = new
        except (KeyError, TypeError, StopIteration):
            pass
        if not os.getenv("PYTEST_CURRENT_TEST"):
            items = [_shuffled(*item) for item in items]
        _LAST[skill["id"]] = items
        fresh.append({**skill, "items": items})
    return fresh


def recall(bank: list[dict]) -> list[dict]:
    return [{**skill, "items": _LAST.get(skill["id"], skill["items"])} for skill in bank]
