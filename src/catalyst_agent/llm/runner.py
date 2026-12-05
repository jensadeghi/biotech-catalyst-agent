"""Sends LLM requests either directly or through the Message Batches API (50% off), under a per-run spend cap."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


@dataclass
class LlmRequest:
    custom_id: str
    model: str
    system: str
    user: str
    schema: dict
    max_tokens: int = 4000


@dataclass
class LlmResult:
    custom_id: str
    data: dict | None
    error: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Spend:
    prices: dict
    cap_usd: float
    spent_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    deferred: int = 0
    notes: list[str] = field(default_factory=list)

    def estimate(self, req: LlmRequest, batch: bool) -> float:
        p = self.prices.get(req.model, {"input": 0, "output": 0})
        est_in = (len(req.system) + len(req.user)) / 3.5   # rough chars-per-token for English text
        est_out = req.max_tokens * 0.4
        cost = (est_in * p["input"] + est_out * p["output"]) / 1e6
        return cost * (0.5 if batch else 1.0)

    def record(self, model: str, inp: int, out: int, batch: bool) -> None:
        p = self.prices.get(model, {"input": 0, "output": 0})
        self.input_tokens += inp
        self.output_tokens += out
        self.spent_usd += (inp * p["input"] + out * p["output"]) / 1e6 * (0.5 if batch else 1.0)


def _params(req: LlmRequest, effort: str) -> dict:
    return {
        "model": req.model,
        "max_tokens": req.max_tokens,
        "system": req.system,
        "messages": [{"role": "user", "content": req.user}],
        "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": req.schema}},
    }


def _parse_message(custom_id: str, msg) -> LlmResult:
    usage = getattr(msg, "usage", None)
    inp, out = (usage.input_tokens, usage.output_tokens) if usage else (0, 0)
    if msg.stop_reason == "refusal":
        return LlmResult(custom_id, None, "model declined the request", inp, out)
    if msg.stop_reason == "max_tokens":
        return LlmResult(custom_id, None, "hit max_tokens before finishing", inp, out)
    text = next((b.text for b in msg.content if b.type == "text"), "")
    try:
        return LlmResult(custom_id, json.loads(text), None, inp, out)
    except json.JSONDecodeError as e:
        return LlmResult(custom_id, None, f"invalid JSON: {e}", inp, out)


class Runner:
    def __init__(self, cfg: dict, client=None):
        self.cfg = cfg["llm"]
        self.spend = Spend(prices=self.cfg["prices"], cap_usd=float(self.cfg["max_spend_usd_per_run"]))
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        self.client = client

    def run(self, requests: list[LlmRequest]) -> dict[str, LlmResult]:
        """Runs as many requests as fit under the spend cap; the rest are left for the next run."""
        batch = self.cfg["mode"] == "batch" and len(requests) >= int(self.cfg["direct_below"])
        budget = self.spend.cap_usd - self.spend.spent_usd
        chosen, est = [], 0.0
        for r in requests:
            e = self.spend.estimate(r, batch)
            if est + e > budget:
                self.spend.deferred += 1
                continue
            chosen.append(r)
            est += e
        if self.spend.deferred:
            self.spend.notes.append(f"{self.spend.deferred} LLM requests deferred to the next run by the ${self.spend.cap_usd:.0f} spend cap")
        if not chosen:
            return {}
        return self._run_batch(chosen) if batch else self._run_direct(chosen)

    def _run_direct(self, requests: list[LlmRequest]) -> dict[str, LlmResult]:
        out = {}
        for r in requests:
            try:
                msg = self.client.messages.create(**_params(r, self.cfg["effort"]))
            except Exception as e:   # one failed call should not sink the run; it is retried next run
                log.warning("LLM call %s failed: %s", r.custom_id, e)
                out[r.custom_id] = LlmResult(r.custom_id, None, f"{type(e).__name__}: {e}")
                continue
            res = _parse_message(r.custom_id, msg)
            self.spend.record(r.model, res.input_tokens, res.output_tokens, batch=False)
            out[r.custom_id] = res
        return out

    def _run_batch(self, requests: list[LlmRequest]) -> dict[str, LlmResult]:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request

        batch = self.client.messages.batches.create(requests=[
            Request(custom_id=r.custom_id, params=MessageCreateParamsNonStreaming(**_params(r, self.cfg["effort"])))
            for r in requests
        ])
        log.info("submitted batch %s with %d requests", batch.id, len(requests))
        deadline = time.monotonic() + 60 * float(self.cfg["batch_max_wait_minutes"])
        while True:
            batch = self.client.messages.batches.retrieve(batch.id)
            if batch.processing_status == "ended":
                break
            if time.monotonic() > deadline:
                self.client.messages.batches.cancel(batch.id)
                self.spend.notes.append(f"batch {batch.id} did not finish in time and was canceled; its work is retried next run")
                return {}
            time.sleep(30)
        by_model = {r.custom_id: r.model for r in requests}
        out = {}
        for item in self.client.messages.batches.results(batch.id):
            if item.result.type == "succeeded":
                res = _parse_message(item.custom_id, item.result.message)
                self.spend.record(by_model[item.custom_id], res.input_tokens, res.output_tokens, batch=True)
            else:
                res = LlmResult(item.custom_id, None, f"batch result {item.result.type}")
            out[item.custom_id] = res
        return out
