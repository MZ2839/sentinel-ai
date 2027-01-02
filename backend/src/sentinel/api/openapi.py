"""Prints the description of the API that the web page's types are made from. From `backend/`:

uv run python -m sentinel.api.openapi > ../frontend/openapi.json

Then run `npm run types` in `frontend/`.
"""

import json

from pydantic import SecretStr

from sentinel.api.app import create_app
from sentinel.core.config import Settings


def describe() -> str:
    # Nothing connects to this database. The description depends only on the code.
    settings = Settings(database_url=SecretStr("postgresql+psycopg://none"))
    return json.dumps(create_app(settings).openapi(), indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    print(describe(), end="")
