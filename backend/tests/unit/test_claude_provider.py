"""The external provider, with a stand-in for Anthropic's servers. Nothing leaves this computer."""

import json
import time
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic import ValidationError

from sentinel.core.config import ModelSettings
from sentinel.core.errors import ModelUnavailableError
from sentinel.investigations.diagnosis import SYSTEM_PROMPT, Answer
from sentinel.investigations.limits import DEFAULT_LIMITS
from sentinel.llm.choose import open_model
from sentinel.llm.claude import PRICES, ClaudeProvider
from sentinel.llm.provider import OllamaProvider
from sentinel.llm.redaction import redact

MODEL = "claude-opus-5-6"
KEY = "PRIVATE KEY"  # written apart, so that the search for secrets does not stop at this file
Handler = Callable[[httpx2.Request], httpx2.Response]


def message(text: str = '{"a": 1}', stop_reason: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [
            {"type": "thinking", "thinking": "", "signature": "x"},
            {"type": "text", "text": text},
        ],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 4_000, "output_tokens": 900},
    }


def provider(handler: Handler) -> ClaudeProvider:
    transport = httpx2.MockTransport(handler)
    client = anthropic.Anthropic(
        api_key="not-a-key", http_client=anthropic.DefaultHttpxClient(transport=transport)
    )
    return ClaudeProvider(client, MODEL)


def ask(handler: Handler, prompt: str = "Why?") -> Any:
    return provider(handler).ask("Rules.", prompt, Answer.model_json_schema(), 10)


def test_an_answer_comes_back_as_text_with_its_cost() -> None:
    requests: list[httpx2.Request] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json=message())

    assert ask(reply) == ('{"a": 1}', True, 4_000, 900)
    [request] = requests
    assert request.extensions["timeout"]["read"] == 10
    body = json.loads(request.content)
    assert (body["model"], body["max_tokens"]) == (MODEL, ClaudeProvider.max_output_tokens)
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    # The API refuses a schema with limits on the length of a list or a text.
    assert "maxItems" in json.dumps(Answer.model_json_schema())
    assert '"maxItems":' not in json.dumps(body["output_config"])
    # Settings that these models refuse.
    assert not body.keys() & {"temperature", "seed", "top_p", "tool_choice"}


def test_tokens_that_were_kept_from_an_earlier_question_are_counted_too() -> None:
    reply = message()
    reply["usage"] |= {"cache_creation_input_tokens": 100, "cache_read_input_tokens": 20}
    assert ask(lambda _: httpx2.Response(200, json=reply)).input_tokens == 4_120


def test_an_answer_that_was_cut_off_says_so() -> None:
    cut = message(stop_reason="max_tokens")
    assert ask(lambda _: httpx2.Response(200, json=cut))[1] is False


@pytest.mark.parametrize("reason", ["refusal", "schema_enforcement_failed", "something_new"])
def test_an_answer_that_must_not_be_used_is_empty_and_still_counted(reason: str) -> None:
    reply = message(text='{"causes": []}', stop_reason=reason)
    assert ask(lambda _: httpx2.Response(200, json=reply)) == ("", True, 4_000, 900)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (400, "usable reply"),
        (401, "did not accept our key"),
        (403, "did not accept our key"),
        (404, "is not available"),
        (429, "usage limit"),
        (529, "usable reply"),
    ],
)
def test_an_error_is_tried_once_and_does_not_repeat_what_was_sent(
    status: int, expected: str
) -> None:
    calls: list[int] = []

    def reply(_: httpx2.Request) -> httpx2.Response:
        calls.append(status)
        error = {"type": "error", "error": {"type": "x", "message": "about hunter2"}}
        return httpx2.Response(status, json=error)

    with pytest.raises(ModelUnavailableError, match=expected) as caught:
        ask(reply)
    assert len(calls) == 1
    assert "hunter2" not in str(caught.value)


def test_no_reply_in_time_is_an_error() -> None:
    def slow(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow")

    with pytest.raises(ModelUnavailableError, match="did not answer in time"):
        ask(slow)


def test_private_values_are_removed_before_anything_is_sent() -> None:
    sent: list[str] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        sent.append(request.content.decode())
        return httpx2.Response(200, json=message())

    private = "sam@example.com could not sign in with password=hunter2"
    provider(reply).ask(private, private, {"type": "object"}, 10)
    assert sent[0].count("[email]") == 2  # in the instructions and in the question
    assert "sam@example.com" not in sent[0]
    assert "hunter2" not in sent[0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("mail to Sam.O+x@mail.example.com.au now", "mail to [email] now"),
        ("call +61 2 5550 0199 today", "call [phone] today"),
        ('{"password": "hunter2", "a": 1}', '{"password": "[secret]", "a": 1}'),
        ("api_key=abc123 next", "api_key=[secret] next"),
        ("Authorization: Bearer abc.def-123", "Authorization: [secret]"),
        ("sent Bearer abcdefgh12345", "sent Bearer [secret]"),
        ("redis://ops:hunter2@parcels-redis:6379/0", "redis://[secret]@parcels-redis:6379/0"),
        ("key sk-ant-api03-abcdefghijkl", "key [secret]"),
        ("eyJhbGci.eyJzdWIi.c2lnbmF0", "[secret]"),
        ("d" * 64, "[secret]"),
        # Each of these got through the first version.
        ("DB_PASSWORD=hunter2 started", "DB_PASSWORD=[secret] started"),
        ("client_secret: hunter2", "client_secret: [secret]"),
        ("secret_key='two words' next", "secret_key='[secret]' next"),
        ('"password": "a\\"b" next', '"password": "[secret]" next'),
        ('"password": "cut off\nnext', '"password": "[secret]"\nnext'),
        ('{\\"token\\": \\"two words\\"}', '{\\"token\\": \\"[secret]\\"}'),
        ("password=one,two;three next", "password=[secret] next"),
        ("Authorization: Basic c2FtOmh1bnRlcjI=", "Authorization: [secret]"),
        ("Cookie: a=1; session=hunter2\nnext", "Cookie: [secret]\nnext"),
        ("redis://:hunter2@parcels-redis:6379", "redis://[secret]@parcels-redis:6379"),
        ("postgres://sam:p@ss@db:5432/x", "postgres://[secret]@db:5432/x"),
        ("AKIAIOSFODNN7EXAMPLE", "[secret]"),
        ("call 0491 570 156 or (02) 5550 0199", "call [phone] or [phone]"),
        # And these got through the second. The keys are made up.
        ("pwd=hunter2 next", "pwd=[secret] next"),
        ("passphrase: hunter2", "passphrase: [secret]"),
        ("DB_CREDENTIALS=sam/hunter2 next", "DB_CREDENTIALS=[secret] next"),
        ("AIza" + "Sy0-_" * 7, "[secret]"),
        ("glpat-" + "aB3_" * 5, "[secret]"),
        ("SG." + "aB3_" * 5 + "." + "xY9-" * 10, "[secret]"),
        ("github_pat_" + "aB3_" * 10, "[secret]"),
        (f"-----BEGIN RSA {KEY}-----\nMIIE+/=\n-----END RSA {KEY}-----\nnext", "[secret]\nnext"),
        (f"-----BEGIN {KEY}----- MIIE cut off", "[secret]"),
    ],
)
def test_what_is_removed(text: str, expected: str) -> None:
    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        SYSTEM_PROMPT,
        "message_id=93d9e46d-c41d-437f-a66d-6494ffbc513d, parcel_id=dc9c2890-72fd-497e-a5a9",
        "One reading a minute: 0, 2, 70, 183. First at 09:19:59 UTC.",
        "KeyError: 'recipient_email' in http://0.0.0.0:8000",
        "It read 4,538 tokens. [E12] metric, unusual",
        "Tokens: 4,538. Attempts: 0. The queue has 0123 waiting.",
        "The API uses its own credentials. ----- BEGIN -----",
    ],
)
def test_evidence_that_a_diagnosis_needs_is_kept(text: str) -> None:
    assert redact(text) == text


@pytest.mark.parametrize(
    "part",
    [
        *("a", "a.", "x-", "password", "token= ", '"', "://", ":", "0 ", "+1", "eyJ-", "eyJ."),
        *("SG.a", "AIza", "glpat-", "-----BEGIN ", f"-----BEGIN {KEY}-----"),
    ],
)
def test_a_very_long_word_cannot_keep_it_busy(part: str) -> None:
    text = "://" + part * (100_000 // len(part))
    began = time.perf_counter()
    redact(text)
    assert time.perf_counter() - began < 1  # 8 seconds when a pattern could begin anywhere


def test_the_cost_follows_the_price_list_and_one_question_fits_the_limit() -> None:
    claude = provider(lambda _: httpx2.Response(500))
    assert claude.cost_usd(1_000_000, 0) == PRICES[MODEL].input
    assert claude.cost_usd(4_000, 900) == Decimal("0.034")
    # Otherwise the default limit would refuse the first question on the most expensive model.
    assert claude.cost_usd(8_000, ClaudeProvider.max_output_tokens) < DEFAULT_LIMITS.cost_usd


def test_a_model_without_a_known_price_is_refused() -> None:
    with pytest.raises(ValueError, match="price of mystery"):
        ClaudeProvider(anthropic.Anthropic(api_key="not-a-key"), "mystery")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({}, "send evidence to another company"),
        ({"anthropic_api_key": "k"}, "send evidence to another company"),
        ({"allow_external_models": True}, "SENTINEL_ANTHROPIC_API_KEY is not set"),
        ({"allow_external_models": True, "anthropic_api_key": ""}, "API_KEY is not set"),
    ],
)
def test_an_external_provider_needs_its_own_permission(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        ModelSettings(llm_provider="anthropic", llm_model=MODEL, **changes)


def test_changing_the_provider_is_only_a_setting() -> None:
    with open_model(ModelSettings()) as model:
        assert isinstance(model, OllamaProvider)
        assert not model.external
    allowed = ModelSettings.model_validate(
        {
            "llm_provider": "anthropic",
            "allow_external_models": True,
            "anthropic_api_key": "not-a-key",
            "llm_model": MODEL,
        }
    )
    with open_model(allowed) as model:
        assert isinstance(model, ClaudeProvider)
        assert (model.model, model.external) == (MODEL, True)


@pytest.mark.parametrize("model", ["gemma4:cloud", "gpt-oss:120b-Cloud", "gemma4:CLOUD "])
def test_the_switch_alone_does_not_let_ollama_send_evidence_away(model: str) -> None:
    with pytest.raises(ValidationError, match="cloud models are not allowed"):
        ModelSettings(llm_model=model, allow_external_models=True)


@pytest.mark.parametrize(
    "url",
    [
        "https://ollama.com",
        "http://models.example.com:11434",
        "http://8.8.8.8:11434",
        "http://[2001:4860:4860::8888]:11434",
        "http://localhost@example.com",
        "http://localhost.example.com",
        "http://host.docker.internal.example.com",
        "localhost:11434",
        "",
    ],
)
def test_ollama_has_to_be_on_this_computer_or_its_own_network(url: str) -> None:
    """The name of the provider says nothing about where the address leads."""
    with pytest.raises(ValidationError, match="OLLAMA_URL"):
        ModelSettings(ollama_url=url, allow_external_models=True)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:11434",
        "http://host.docker.internal:11434",
        "http://ollama:11434",  # another container
        "http://127.0.0.1:11434",
        "http://192.168.1.20:11434",
        "http://[::1]:11434",
    ],
)
def test_an_address_nearby_is_allowed(url: str) -> None:
    assert ModelSettings(ollama_url=url).ollama_url == url
