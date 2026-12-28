"""Forced scoring: the sum covers the whole answer however it is cut into tokens, and whatever goes wrong leaves the line with the person."""
import io
import json
import math
import urllib.error

import pytest

from aushank import forced
from aushank.match import CHECK, NO_MATCH, STOP, Candidate, Decision
from aushank.registry import Failed


def answer_of(pieces, head=("<s>", "<|im_start|>assistant\n"), more=None):
    """A reply of vLLM: the first token of a prompt has no probability."""
    toks = [(h, -3.0) for h in head] + list(pieces)
    rows = [None] + [{str(i): {"logprob": lp, "rank": 1, "decoded_token": t}, **((more or {}).get(i, {}))} for i, (t, lp) in enumerate(toks) if i]
    return {"prompt_logprobs": rows, "prompt_token_ids": list(range(len(toks))), "choices": [{"message": {"content": "x"}}]}


class Server:
    model, extra, stop = "patram", {"top_k": -1}, ""

    def __init__(self, table=None, error=None):
        self.table, self.error, self.bodies = table, error, []

    def picture(self, img):
        return "data:image/jpeg;base64,AA"

    def _call(self, path, body):
        assert path == "/chat/completions"
        self.bodies.append(body)
        if self.error:
            raise self.error
        return self.table[body["messages"][-1]["content"]]


def test_a_number_that_splits_into_other_tokens_is_compared_by_its_sum():
    a, b = forced.reply("EE26A005"), forced.reply("EE26A008")
    s = Server({a: answer_of([('{"', -.1), ('batch', -.1), ('":', -.1), (' "', -.1), ('EE', -.2), ('26', -.1), ('A', -.1), ('005', -.3), ('"}', -.1)]),
                b: answer_of([('{"', -.1), ('batch', -.1), ('":', -.1), (' "', -.1), ('EE', -.2), ('26', -.1), ('A00', -.4), ('8', -4.), ('"', -.1), ('}', -.1)])})
    x = forced.VLLM(s)
    r = forced.ratios(x, None, "PARACIP 500", "EE26A005", ["EE26A008", "EE26A005"])
    assert list(r) == ["EE26A008"] and r["EE26A008"] == pytest.approx(-5.3 + 1.2)
    assert s.bodies[0]["continue_final_message"] is True and s.bodies[0]["add_generation_prompt"] is False and s.bodies[0]["prompt_logprobs"] == 0
    assert "stream" not in s.bodies[0] and all("EE26A00" not in json.dumps(q["messages"][0]) for q in s.bodies)        # no candidate stands in the question


def test_tokens_that_cross_an_edge_count_whole():
    text = forced.reply("AB1")
    inside = [('{"batch": ', -.5), ('"AB', -.25), ('1"}', -.125)]
    assert forced.from_vllm(answer_of(inside), text) == pytest.approx(-.875)
    glued = [('\n{"batch', -.5), ('": "AB', -.25), ('1"}', -.125)]                  # the first token also holds what stands before the answer
    assert forced.from_vllm(answer_of(glued), text) == pytest.approx(-.875)


def test_the_closing_quote_keeps_a_shorter_number_from_winning():
    long, short = forced.reply("EE26A005"), forced.reply("EE26A00")
    start = [('{"batch": "', -.1), ('EE26A00', -.1)]
    assert forced.from_vllm(answer_of(start + [('5', -.1), ('"}', -.1)]), long) > forced.from_vllm(answer_of(start + [('"}', -6.)]), short)


def test_only_the_token_that_is_there_counts_when_alternatives_come_too():
    text = forced.reply("A1")
    d = answer_of([('{"batch": "A', -.1), ('1', -2.), ('"}', -.1)], more={3: {"99": {"logprob": -.01, "rank": 1, "decoded_token": "7"}}})
    assert forced.from_vllm(d, text) == pytest.approx(-2.2)
    del d["prompt_token_ids"]
    with pytest.raises(forced.Unsupported):
        forced.from_vllm(d, text)


@pytest.mark.parametrize("d", [{}, {"prompt_logprobs": None}, {"prompt_logprobs": [None]}, answer_of([('{"batch": "ZZ1"}', -.1), ("<|im_end|>\n", -.1)]),      # the server closed the answer and began a new one
                               {**answer_of([('{"batch": "ZZ1"}', -.1)]), "prompt_token_ids": [1]}])
def test_a_server_that_ignores_the_fields_is_asked_once(d):
    s = Server({forced.reply(n): d for n in ("ZZ1", "ZY1")})
    x = forced.VLLM(s)
    assert forced.ratios(x, None, "row", "ZZ1", ["ZY1"]) is None and not x.available and x.why
    assert forced.ratios(x, None, "row", "ZZ1", ["ZY1"]) is None and len(s.bodies) == 1


@pytest.mark.parametrize("error,off", [(urllib.error.HTTPError("u", 400, "no", {}, io.BytesIO()), True), (urllib.error.HTTPError("u", 422, "no", {}, io.BytesIO()), True),
                                       (urllib.error.HTTPError("u", 503, "busy", {}, io.BytesIO()), False), (TimeoutError(), False), (json.JSONDecodeError("x", "", 0), False)])
def test_a_refusal_ends_it_and_a_hiccup_does_not(error, off):
    x = forced.VLLM(Server(error=error))
    assert x.score(None, "q", ["a"]) is None and x.available is not off


def test_the_failed_number_takes_the_form_on_the_page():
    assert forced.as_printed("EE-26/A005", "EE26A008") == "EE-26/A008"
    assert forced.as_printed("EE-26A05", "EE26A005").replace("-", "") == "EE26A005" and "-" in forced.as_printed("EE-26A05", "EE26A005")
    assert forced.as_printed("SB19625", "SB9625") == "SB9625" and forced.as_printed("ABC", "ABC12") == "ABC12" and forced.as_printed("X1", "QQ77") == "QQ77"
    for raw, listed in (("EE-26/A005", "8E26A00"), ("a.b.1", "AB12"), ("1-1-1", "2")):
        assert "".join(c for c in forced.as_printed(raw, listed) if c.isalnum()).upper() == listed


def check(code="EE26A008", always=False, status=CHECK):
    return Decision(status, 2.0, ["doubt"], [Candidate(Failed("x", code), 2.0, [(7, "8", "5")], None, 0.0)], always)


def test_it_can_only_take_a_doubtful_line_from_the_person():
    clear, unclear = {"EE26A008": -9.0}, {"EE26A008": -1.0}
    assert forced.settle(check(), clear).status == NO_MATCH and forced.settle(check(), unclear).status == CHECK
    assert forced.settle(check(), {"EE26A008": 9.0}).status == CHECK                       # the picture speaks for the failed one: a person looks, never STOP
    assert forced.settle(check(), None).status == CHECK
    assert forced.settle(check(), {"OTHER": -9.0}).status == CHECK                         # not asked about this failed number
    assert forced.settle(check(always=True), clear).status == CHECK and forced.settle(check(status=STOP), clear).status == STOP
    assert forced.settle(Decision(CHECK, 1.0, ["very unsure"], []), clear).status == CHECK    # another text altogether: there is nothing to compare


def test_nothing_to_compare_costs_no_call():
    s = Server({})
    assert forced.ratios(forced.VLLM(s), None, "row", "EE26A005", ["EE26A005"]) is None and forced.ratios(forced.VLLM(s), None, "row", "", ["A1"]) is None and not s.bodies


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("AUSHANK_FORCED", raising=False)
    assert not forced.enabled()
    monkeypatch.setenv("AUSHANK_FORCED", "1")
    assert forced.enabled()


def test_the_local_route_gives_the_same_sum_as_one_pass_for_each_answer():
    """A small random model with one token for each character: sharing the common part must not change a number."""
    torch = pytest.importorskip("torch")
    tf = pytest.importorskip("transformers")
    torch.manual_seed(1)
    cfg = tf.LlamaConfig(vocab_size=130, hidden_size=32, intermediate_size=48, num_hidden_layers=2, num_attention_heads=2, max_position_embeddings=400)
    model = tf.LlamaForCausalLM(cfg).eval()

    class Proc:
        class tokenizer:
            @staticmethod
            def decode(ids):
                return "".join(map(chr, ids))

        def apply_chat_template(self, messages, **kw):
            return "USER " + messages[0]["content"][1]["text"] + "\nASSISTANT\n"

        def __call__(self, text, images, return_tensors):
            ids = torch.tensor([[ord(c) for c in text[0]]])
            return {"input_ids": ids, "attention_mask": torch.ones_like(ids)}
    p, answers = Proc(), [forced.reply(n) for n in ("EE26A005", "EE26A008", "EE26A0055")]
    got = forced.Local(model, p).score(None, "what?", answers)
    for a, x in zip(answers, got):
        ids = p([p.apply_chat_template([{"content": [0, {"text": "what?"}]}]) + a], None, "pt")["input_ids"]
        with torch.no_grad():
            lp = torch.log_softmax(model(ids).logits[0].float(), -1)
        n = ids.shape[1]
        assert x == pytest.approx(sum(float(lp[i - 1, ids[0, i]]) for i in range(n - len(a), n)), abs=1e-3)
    assert not math.isclose(got[0], got[1])


@pytest.mark.parametrize("bad", [math.nan, -math.inf - -math.inf])
def test_an_answer_that_is_no_number_clears_nothing(bad):
    from aushank.match import Candidate, Decision
    from aushank.registry import Failed
    d = Decision("check", 3.0, ["doubt"], [Candidate(Failed("X", "EE26A008"), 3.0, [], True, 0)], close=1)
    assert forced.settle(d, {"EE26A008": bad}).status == "check" and forced.settle(d, {"EE26A008": -99.0}).status == "no_match"
    d.close = 2                                                                              # another failed number is as close and was not asked about
    assert forced.settle(d, {"EE26A008": -99.0}).status == "check"
