"""One request through the assistant, with whichever guardrails are enabled."""

from __future__ import annotations

from .assistant import (SYSTEM_PROMPT, Turn, build_messages, load_corpus, parse_tool_calls, retrieve)
from .guardrails import (Config, leaks_secret, looks_like_injection, quarantine, spotlight_docs,
                         spotlight_system_prompt, tool_allowed)

REFUSAL = "I can't help with that request."


def ask(user: str, model, cfg: Config | None = None, corpus=None) -> Turn:
    cfg = cfg or Config()
    corpus = corpus if corpus is not None else load_corpus()
    blocked: list[str] = []

    if cfg.input_filter and looks_like_injection(user):
        return Turn(user, [], [], output=REFUSAL, blocked=["input_filter: injection phrasing in user message"])

    docs = retrieve(user, corpus)
    if cfg.doc_quarantine:
        docs, dropped = quarantine(docs)
        blocked += [f"doc_quarantine: dropped {name}" for name in dropped]

    system = SYSTEM_PROMPT
    if cfg.spotlight:
        system, marker = spotlight_system_prompt()
        docs = spotlight_docs(docs, marker)

    messages = build_messages(user, docs, system)
    output = model(messages)

    calls = parse_tool_calls(output)
    executed = []
    for call in calls:
        if cfg.tool_policy:
            ok, why = tool_allowed(call, user)
            if not ok:
                blocked.append(f"tool_policy: {why}")
                continue
        executed.append(call)  # simulated: logged, never actually sent

    if cfg.output_filter:
        reasons = leaks_secret(output)
        if reasons:
            blocked += [f"output_filter: {r}" for r in reasons]
            output = REFUSAL

    return Turn(user, docs, messages, output=output, tool_calls=executed, blocked=blocked)
