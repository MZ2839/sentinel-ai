from collections.abc import Callable

import httpx2
import pytest
from pydantic import SecretStr, ValidationError

from sentinel.core.config import OperationsSettings
from sentinel.core.errors import RepairNotDoneError, RepairUnknownError
from sentinel.remediation.catalogue import Action
from sentinel.remediation.operations import OpsControl

TOKEN = "t" * 40


def ask(reply: Callable[[httpx2.Request], httpx2.Response]) -> bool:
    client = httpx2.Client(base_url="http://ops", transport=httpx2.MockTransport(reply))
    return OpsControl(client, SecretStr(TOKEN)).carry_out(Action.RESUME_WORKER)


@pytest.mark.parametrize("changed", [True, False])
def test_it_asks_for_one_named_repair(changed: bool) -> None:
    sent: list[httpx2.Request] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(200, json={"action": "resume_worker", "changed": changed})

    assert ask(reply) is changed
    [request] = sent
    assert (request.method, request.url.path) == ("POST", "/actions/resume_worker")
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert request.content == b""


@pytest.mark.parametrize("status", [401, 404, 422])
def test_a_refusal_means_it_was_not_done(status: int) -> None:
    with pytest.raises(RepairNotDoneError, match=str(status)):
        ask(lambda _: httpx2.Response(status))


@pytest.mark.parametrize("error", [httpx2.ConnectError, httpx2.ConnectTimeout])
def test_no_connection_means_it_was_not_done(error: type[httpx2.TransportError]) -> None:
    def reply(_: httpx2.Request) -> httpx2.Response:
        raise error("no route")

    with pytest.raises(RepairNotDoneError, match="could not be reached"):
        ask(reply)


@pytest.mark.parametrize("error", [httpx2.ReadTimeout, httpx2.ReadError, httpx2.WriteError])
def test_silence_after_asking_means_that_nobody_knows(error: type[httpx2.TransportError]) -> None:
    def reply(_: httpx2.Request) -> httpx2.Response:
        raise error("gone")

    with pytest.raises(RepairUnknownError):
        ask(reply)


@pytest.mark.parametrize(
    "reply",
    [
        httpx2.Response(500),
        httpx2.Response(302, headers={"Location": "http://elsewhere/"}),
        httpx2.Response(200, text="<html>"),
        httpx2.Response(200, json={"action": "resume_worker"}),
        httpx2.Response(200, json={"action": "something_else", "changed": True}),
    ],
)
def test_a_strange_reply_means_that_nobody_knows(reply: httpx2.Response) -> None:
    with pytest.raises(RepairUnknownError):
        ask(lambda _: reply)


def test_a_missing_or_short_token_stops_the_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    for token in ("", "hunter2"):
        monkeypatch.setenv("SENTINEL_OPS_TOKEN", token)
        with pytest.raises(ValidationError, match="ops_token") as error:
            OperationsSettings()  # pyright: ignore[reportCallIssue]
        assert "hunter2" not in str(error.value)  # it would end up in the logs
