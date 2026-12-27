"""The `sentinel-runbooks` command."""

import argparse
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from sentinel.core.config import Settings
from sentinel.core.db import build_engine, build_session_factory
from sentinel.core.errors import SentinelError
from sentinel.incidents.models import MonitoredService
from sentinel.knowledge.documents import read_folder
from sentinel.knowledge.search import search_runbooks
from sentinel.knowledge.service import load_runbooks


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sentinel-runbooks", description="Manage runbooks.")
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("load", help="make the database match a folder of runbooks")
    load.add_argument("folder", type=Path)
    search = commands.add_parser("search", help="show the sections that match some words")
    search.add_argument("words")
    search.add_argument("--service", help="prefer runbooks for this service")
    options = parser.parse_args(arguments)

    settings = Settings()  # pyright: ignore[reportCallIssue]
    engine = build_engine(settings.database_url.get_secret_value())
    try:
        with build_session_factory(engine)() as session:
            if options.command == "load":
                _load(session, options.folder)
            else:
                _search(session, options.words, options.service)
    except SentinelError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


def _load(session: Session, folder: Path) -> None:
    result = load_runbooks(session, read_folder(folder))
    for change, slugs in result._asdict().items():
        print(f"{change}: {', '.join(slugs) or 'none'}")


def _search(session: Session, words: str, service: str | None) -> None:
    service_id = None
    if service:
        service_id = session.scalar(
            select(MonitoredService.id).where(MonitoredService.slug == service)
        )
        if service_id is None:
            raise SentinelError(f"There is no service called '{service}'.")
    for section in search_runbooks(session, words, service_id):
        print(f"{section.score:.4f}  {section.slug} v{section.version}  {section.heading}")


def run() -> None:
    sys.exit(main())
