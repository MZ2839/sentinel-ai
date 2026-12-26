"""The `sentinel-user` command. There is no public sign-up, so accounts are made on the server."""

import argparse
import sys
from getpass import getpass

from pydantic import ValidationError

from sentinel.auth.permissions import Role
from sentinel.auth.schemas import UserCreate
from sentinel.auth.service import create_user
from sentinel.core.config import Settings
from sentinel.core.db import build_engine, build_session_factory
from sentinel.core.errors import ConflictError


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sentinel-user", description="Manage Sentinel accounts.")
    create = parser.add_subparsers(dest="command", required=True).add_parser(
        "create", help="create an account and ask for its password"
    )
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True, help="shown in incident timelines")
    create.add_argument("--role", required=True, choices=[role.value for role in Role])
    options = parser.parse_args(arguments)

    try:
        data = UserCreate(
            email=options.email,
            name=options.name,
            role=options.role,
            password=_read_password(),  # pyright: ignore[reportArgumentType]
        )
    except ValidationError as error:
        # Pydantic's own message is not printed, because it can repeat what was typed.
        for problem in error.errors(include_input=False):
            print(f"{problem['loc'][0]}: {problem['msg']}", file=sys.stderr)
        return 1

    settings = Settings()  # pyright: ignore[reportCallIssue]
    engine = build_engine(settings.database_url.get_secret_value())
    try:
        with build_session_factory(engine)() as session:
            user = create_user(session, data)
    except ConflictError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"Created {user.email} as {user.role}.")
    return 0


def _read_password() -> str:
    """Never an argument, because those are saved in shell history and visible to other programs."""
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\n")
    while True:
        password = getpass("Password (at least 12 characters): ")
        if getpass("Repeat it: ") == password:
            return password
        print("Those did not match. Try again.", file=sys.stderr)


def run() -> None:
    sys.exit(main())
