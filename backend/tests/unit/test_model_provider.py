import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from pydantic import ValidationError

from sentinel.core.config import ModelSettings
from sentinel.core.errors import ModelUnavailableError
from sentinel.llm.provider import ModelReply, OllamaProvider

SCHEMA = {"type": "object"}
GOOD: dict[str, Any] = {
    "message": {"role": "assistant", "content": '{"a": 1}'},
    "done_reason": "stop",
    "prompt_eval_count": 2652,
    "eval_count": 200,
}


def provider(reply: Callable[[httpx2.Request], httpx2.Response]) -> OllamaProvider:
    client = httpx2.Client(base_url="http://ollama", transport=httpx2.MockTransport(reply))
    return OllamaProvider(client, "small", 16_384)


def test_the_answer_comes_back_as_text_with_its_cost() -> None:
    sent: list[dict[str, Any]] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json=GOOD)

    assert provider(reply).ask("Rules.", "Why?", SCHEMA, 10) == ModelReply(
        '{"a": 1}', True, 2652, 200
    )
    [body] = sent
    assert (body["model"], body["format"], body["stream"]) == ("small", SCHEMA, False)
    # The default size is too small, and part of the evidence must never be dropped quietly.
    assert (body["options"]["num_ctx"], body["truncate"]) == (16_384, False)


def test_an_answer_that_was_cut_off_says_so() -> None:
    cut_off = GOOD | {"done_reason": "length"}
    assert not provider(lambda _: httpx2.Response(200, json=cut_off)).ask("", "", {}, 10).finished


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (httpx2.Response(404, json={"error": "model not found"}), "small is not installed"),
        (httpx2.Response(400, json={"error": "exceeds the context"}), "usable reply"),
        (httpx2.Response(200, text="<html>"), "usable reply"),
        (httpx2.Response(200, json={"message": {}}), "usable reply"),
    ],
)
def test_no_usable_reply_is_an_error(reply: httpx2.Response, message: str) -> None:
    with pytest.raises(ModelUnavailableError, match=message):
        provider(lambda _: reply).ask("", "", {}, 10)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx2.ReadTimeout("slow"), "did not answer in time"),
        (httpx2.ConnectError("refused"), "usable reply"),
    ],
)
def test_a_model_that_is_away_is_an_error(error: Exception, message: str) -> None:
    def fail(_: httpx2.Request) -> httpx2.Response:
        raise error

    with pytest.raises(ModelUnavailableError, match=message):
        provider(fail).ask("", "", {}, 10)


@pytest.mark.parametrize("name", ["gpt-oss:20b-cloud", "gemma4:cloud"])
def test_a_model_on_someone_elses_computer_is_refused(name: str) -> None:
    with pytest.raises(ValidationError, match="cloud models are not allowed"):
        ModelSettings(llm_model=name)
