"""Command line: ``investigator review <papers-folder> --out <output-folder>``.

Exit codes: 0 every paper reviewed; 1 at least one paper failed (its dossier says why; the others
are written); 2 usage, configuration or provider error (nothing useful could be produced).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx
from pydantic import ValidationError

from investigator import logging_setup
from investigator.collection import PaperInput, discover
from investigator.config import Settings, get_settings
from investigator.domain import ProviderChoice
from investigator.firecrawl import FirecrawlClient
from investigator.i18n import LANGUAGES
from investigator.llm import factory
from investigator.llm.base import PROVIDER_LEVEL_ERRORS, LimitedLLM, LLMClient
from investigator.llm.factory import StagePlan
from investigator.llm.local_client import LocalLLM
from investigator.review_graph import ReviewDeps, ReviewResult, run_review

logger = logging.getLogger(__name__)

EXIT_OK = 0
EXIT_PAPER_FAILED = 1
EXIT_USAGE = 2


class UsageError(Exception):
    """A problem with the command's arguments; the message is printed as is."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="investigator", description="Review a collection of scientific papers."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    review = sub.add_parser("review", help="review every paper in a folder and write HTML dossiers")
    review.add_argument("papers", type=Path, help="folder with one sub-folder per paper")
    review.add_argument(
        "--out", type=Path, required=True, help="output folder for the dossiers and index.html"
    )
    review.add_argument(
        "--paper", action="append", default=[], metavar="ID", help="review only this paper ID (repeatable)"
    )
    review.add_argument("--no-web", action="store_true", help="skip Firecrawl web context")
    review.add_argument(
        "--language",
        choices=LANGUAGES,
        default=None,
        help="dossier language: en or es (default: INVESTIGATOR_DOSSIER_LANGUAGE, else en)",
    )
    return parser


def _validate(papers_dir: Path, out_dir: Path, only: Sequence[str]) -> list[PaperInput]:
    if not papers_dir.is_dir():
        raise UsageError(f"papers folder not found: {papers_dir}")
    papers_resolved = papers_dir.resolve()
    out_resolved = out_dir.resolve()
    if out_resolved == papers_resolved or out_resolved.is_relative_to(papers_resolved):
        raise UsageError("--out must not be the papers folder or inside it (the inputs are never written to)")
    try:
        papers = discover(papers_dir, only)
    except ValueError as err:
        raise UsageError(str(err)) from err
    if not papers:
        raise UsageError(f"no papers found in {papers_dir} (expected one sub-folder per paper)")
    return papers


@dataclass
class LLMSetup:
    """The stage plan and one client per distinct (provider, model) in it."""

    plan: StagePlan
    clients: dict[ProviderChoice, LLMClient]


def build_llms(settings: Settings) -> LLMSetup:
    """Resolve every stage's provider (``LLMConfigError`` on a misconfigured one) and build clients."""
    plan = factory.resolve_stages(settings)
    return LLMSetup(plan=plan, clients=factory.build_clients(plan, settings))


async def _close_all(clients: Sequence[LLMClient]) -> None:
    for client in clients:
        try:
            await client.aclose()
        except Exception as err:  # one client failing to close must not leave the others open
            logger.warning("LLM client not closed provider=%s error=%s", client.name, type(err).__name__)


async def _run(papers: list[PaperInput], out_dir: Path, settings: Settings, use_web: bool) -> ReviewResult:
    setup = build_llms(settings)
    http: httpx.AsyncClient | None = None
    web: FirecrawlClient | None = None
    try:
        # A dead or wrong local server fails here, before any paper is read (exit 2).
        for client in setup.clients.values():
            if isinstance(client, LocalLLM):
                await client.preflight()
        # One semaphore per client, except that every local model shares one: they run on the same
        # server, and INVESTIGATOR_LOCAL_CONCURRENCY caps calls to that server (CR-4).
        local_sem = asyncio.Semaphore(settings.local_concurrency)
        limited: dict[ProviderChoice, LLMClient] = {
            choice: LimitedLLM(
                client,
                local_sem if choice.provider == "local" else asyncio.Semaphore(settings.llm_concurrency),
            )
            for choice, client in setup.clients.items()
        }
        if use_web:
            http = httpx.AsyncClient(timeout=settings.firecrawl_timeout_s)
            web = FirecrawlClient(
                settings.firecrawl_url,
                http,
                asyncio.Semaphore(settings.firecrawl_concurrency),
                max_source_chars=settings.max_source_chars,
                min_source_chars=settings.min_source_chars,
            )
        deps = ReviewDeps(
            llm=limited[setup.plan.default],
            web=web,
            settings=settings,
            out_dir=out_dir,
            paper_semaphore=asyncio.Semaphore(settings.paper_concurrency),
            stage_llms={stage: limited[choice] for stage, choice in setup.plan.stages.items()},
        )
        return await run_review(papers, deps, setup.plan)
    finally:
        await _close_all(list(setup.clients.values()))
        if http is not None:
            await http.aclose()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = get_settings()
    except ValidationError as err:  # e.g. an unknown stage in INVESTIGATOR_STAGE_PROVIDERS
        first = err.errors()[0]
        field = ".".join(str(p) for p in first.get("loc", ()))
        print(f"investigator: invalid configuration: {field}: {first['msg']}", file=sys.stderr)
        return EXIT_USAGE
    if args.language:
        # a copy: the cached settings stay untouched; argparse choices already validated the value
        settings = settings.model_copy(update={"dossier_language": args.language})
    logging_setup.configure(settings.log_level)
    try:
        papers = _validate(args.papers, args.out, args.paper)
    except UsageError as err:
        print(f"investigator: {err}", file=sys.stderr)
        return EXIT_USAGE
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        result = asyncio.run(_run(papers, args.out, settings, use_web=not args.no_web))
    except PROVIDER_LEVEL_ERRORS as err:
        logger.error("review aborted provider=%s error=%s", err.provider, type(err).__name__)
        print(f"investigator: the LLM provider cannot be used: {err.user_message}", file=sys.stderr)
        return EXIT_USAGE
    except OSError as err:  # index.html / collection.json could not be written (plan: Failure design)
        logger.error("review output not written error=%s", type(err).__name__)
        print(f"investigator: the collection index could not be written: {err}", file=sys.stderr)
        return EXIT_PAPER_FAILED
    print(f"Reviewed {result.run.papers_ok} paper(s), {result.run.papers_failed} failed.")
    print(f"Open {result.index_path.resolve()}")
    return EXIT_PAPER_FAILED if result.run.papers_failed else EXIT_OK


def entry() -> None:
    sys.exit(main())
