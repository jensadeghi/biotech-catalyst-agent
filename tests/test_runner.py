import json
from types import SimpleNamespace as NS

from catalyst_agent.llm.runner import LlmRequest, Runner


def msg(data, stop="end_turn"):
    return NS(stop_reason=stop, usage=NS(input_tokens=1000, output_tokens=200),
              content=[NS(type="text", text=json.dumps(data))])


class FakeMessages:
    def __init__(self, replies):
        self.replies, self.calls = replies, []

    def create(self, **params):
        self.calls.append(params)
        return self.replies.pop(0)


def runner(cfg, replies, **llm):
    cfg = {**cfg, "llm": {**cfg["llm"], "mode": "direct", **llm}}
    return Runner(cfg, client=NS(messages=FakeMessages(replies)))


def req(i):
    return LlmRequest(custom_id=f"x-{i}", model="claude-sonnet-5-5", system="s", user="u" * 350, schema={"type": "object"})


def test_direct_calls_parse_json_and_record_spend(cfg):
    r = runner(cfg, [msg({"catalysts": []}), msg({}, stop="refusal")])
    out = r.run([req(1), req(2)])
    assert out["x-1"].data == {"catalysts": []} and out["x-2"].data is None and "declined" in out["x-2"].error
    call = r.client.messages.calls[0]
    assert call["output_config"]["format"]["type"] == "json_schema" and call["model"] == "claude-sonnet-5-5"
    assert r.spend.input_tokens == 2000 and r.spend.spent_usd > 0


def test_spend_cap_defers_requests(cfg):
    r = runner(cfg, [msg({})], max_spend_usd_per_run=0.0)
    assert r.run([req(1)]) == {} and r.spend.deferred == 1 and "deferred" in r.spend.notes[0]


def test_max_tokens_is_an_error(cfg):
    r = runner(cfg, [msg({}, stop="max_tokens")])
    assert "max_tokens" in r.run([req(1)])["x-1"].error
