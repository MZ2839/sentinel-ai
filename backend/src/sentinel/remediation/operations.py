"""Asks the simulated company's operations service to carry out one repair from the catalogue."""

from typing import Protocol

import httpx2
from pydantic import BaseModel, SecretStr, ValidationError

from sentinel.core.errors import RepairNotDoneError, RepairUnknownError
from sentinel.remediation.catalogue import Action

SECONDS = 10


class Operations(Protocol):
    def carry_out(self, action: Action) -> bool:
        """Return whether anything changed. This does not say whether it helped.

        Raise RepairNotDoneError if it certainly was not done, and RepairUnknownError if nobody
        can tell. The difference matters, because a repair must not be repeated blindly.
        """
        ...


class _Reply(BaseModel):
    action: Action
    changed: bool


class OpsControl:
    def __init__(self, client: httpx2.Client, token: SecretStr) -> None:
        self._client = client
        self._token = token

    def carry_out(self, action: Action) -> bool:
        headers = {"Authorization": f"Bearer {self._token.get_secret_value()}"}
        try:
            response = self._client.post(f"/actions/{action}", headers=headers, timeout=SECONDS)
        except (httpx2.ConnectError, httpx2.ConnectTimeout) as error:
            # No connection was made, so the request was never sent.
            raise RepairNotDoneError("The operations service could not be reached.") from error
        except httpx2.HTTPError as error:
            raise RepairUnknownError("The operations service did not answer.") from error
        if response.is_client_error:
            raise RepairNotDoneError(
                f"The operations service refused the request ({response.status_code})."
            )
        try:
            reply = _Reply.model_validate(response.raise_for_status().json())
        except (httpx2.HTTPError, ValidationError, ValueError) as error:
            raise RepairUnknownError(
                f"The operations service gave no usable answer ({response.status_code})."
            ) from error
        if reply.action is not action:
            raise RepairUnknownError("The operations service answered about another action.")
        return reply.changed
