"""One-shot demonstration of the whole pipeline, offline.

    python -m pycson.cli.demo

The run follows the V1 operating mode from ADR-0001: fetch, validate,
persist, calculate, record, exit. Nothing runs in the background.

  1. The example contract decides which output quotes are needed.
  2. The Steam connector fetches and validates them. One extra request gets a
     malformed reply, to show a classified failure.
  3. Successes and the failure go into the append-only SQLite store.
  4. The newest quotes are read back with SQL and checked for freshness.
     Stale quotes stop the run (fail-closed).
  5. The engine computes the contract's expected value exactly.
  6. An AnalysisRun is stored, then replayed from the stored observations.

The demo never touches the network. Replies come from ``SAMPLE_RESPONSES``:
hand-written bodies in the format the connector expects. They are not market
data, so the money figures are illustrative. Skin names, collections and float
ranges are real catalogue facts.

Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable, Sequence, TextIO
from uuid import uuid4

from pycson.connectors.steam.priceoverview import (
    CONNECTOR_VERSION,
    NORMALIZER_VERSION,
    PARSER_VERSION,
    SteamPriceOverviewRequest,
    SteamTransport,
    execute_priceoverview,
)
from pycson.connectors.steam.result_types import (
    CompletedHttpResponse,
    SteamQuoteSuccess,
    TransportFailure,
)
from pycson.contracts import (
    Actionability,
    AnalysisRun,
    AnalysisRunStatus,
    FreshnessPolicy,
    QuoteObservation,
    assess_freshness,
)
from pycson.engine.tradeup import (
    ENGINE_VERSION,
    SkinRange,
    TradeUpInput,
    TradeUpResult,
    evaluate_trade_up,
    to_decimal,
)
from pycson.repository.sqlite_store import SqliteObservationStore

EXIT_OK = 0
EXIT_USAGE = 2  # the same code argparse uses
EXIT_NOT_ACTIONABLE = 3

SOURCE = "steam"
APP_ID = "730"
CURRENCY_ID = "23"
CURRENCY = "CNY"
DEFAULT_MAX_AGE_MINUTES = 15
# Illustrative seller fee. Real fee tables live in the research prototype.
DEFAULT_FEE_RATE = Decimal("0.15")

WEAR_NAMES = {
    "FN": "Factory New",
    "MW": "Minimal Wear",
    "FT": "Field-Tested",
    "WW": "Well-Worn",
    "BS": "Battle-Scarred",
}

D = Decimal

# Catalogue facts (checked against the research catalogue in the test suite).
OVERPASS = "The Overpass Collection"
DUST_2 = "The Dust 2 Collection"
XM1014_VARICAMO_BLUE = SkinRange("XM1014 | VariCamo Blue", OVERPASS, "mil-spec", D("0"), D("0.5"))
M4A1S_VARICAMO = SkinRange("M4A1-S | VariCamo", DUST_2, "mil-spec", D("0"), D("0.6"))
OUTPUT_POOLS = {
    OVERPASS: (
        SkinRange("AWP | Pink DDPAT", OVERPASS, "restricted", D("0.06"), D("0.8")),
        SkinRange("USP-S | Road Rash", OVERPASS, "restricted", D("0"), D("1")),
    ),
    DUST_2: (SkinRange("P2000 | Amber Fade", DUST_2, "restricted", D("0"), D("0.4")),),
}

# The example contract: what was bought, at which float, for how much (CNY).
EXAMPLE_INPUTS = (
    (XM1014_VARICAMO_BLUE, D("0.10"), D("2.60"), 7),
    (M4A1S_VARICAMO, D("0.18"), D("5.10"), 3),
)

FAILURE_EXAMPLE_ITEM = "AK-47 | Redline (Field-Tested)"

# Hand-written replies in the connector's wire format. Not market data.
SAMPLE_RESPONSES = {
    "AWP | Pink DDPAT (Field-Tested)": {
        "success": True, "lowest_price": "¥ 46.50", "median_price": "¥ 47.10", "volume": "132",
    },
    "USP-S | Road Rash (Field-Tested)": {
        "success": True, "lowest_price": "¥ 61.80", "median_price": "¥ 60.90", "volume": "58",
    },
    "P2000 | Amber Fade (Minimal Wear)": {"success": True, "lowest_price": "¥ 14.20"},
    # A price the strict grammar does not accept: the connector must refuse it.
    FAILURE_EXAMPLE_ITEM: {"success": True, "lowest_price": "88,50 CNY", "volume": "1,204"},
}


class SampleTransport:
    """Replays ``SAMPLE_RESPONSES``. It opens no connection."""

    def request(
        self, request: SteamPriceOverviewRequest, timeout_seconds: float
    ) -> CompletedHttpResponse:
        payload = SAMPLE_RESPONSES.get(request.market_hash_name)
        if payload is None:
            raise TransportFailure("No sample response exists for this item.")
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return CompletedHttpResponse(
            200, (("Content-Type", "application/json; charset=utf-8"),), body
        )


@dataclass(frozen=True, slots=True)
class NeededQuote:
    skin_id: str
    wear: str
    market_hash_name: str


def example_inputs() -> list[TradeUpInput]:
    return [
        TradeUpInput(skin, float_value, cost)
        for skin, float_value, cost, count in EXAMPLE_INPUTS
        for _ in range(count)
    ]


def needed_quotes(inputs: Sequence[TradeUpInput]) -> list[NeededQuote]:
    """Which output quotes the contract needs. Pure: computed before any fetch."""
    shape = evaluate_trade_up(inputs, OUTPUT_POOLS, {})
    return [
        NeededQuote(o.skin_id, o.wear, f"{o.skin_id} ({WEAR_NAMES[o.wear]})") for o in shape.outcomes
    ]


def evaluate_from_observations(
    inputs: Sequence[TradeUpInput],
    needed: Sequence[NeededQuote],
    observations: Sequence[QuoteObservation],
    fee_rate: Decimal,
) -> TradeUpResult:
    """The deterministic path that both the first run and the replay go through."""
    by_name = {o.identity.canonical_item_key: o for o in observations}
    prices = {}
    for quote in needed:
        observation = by_name.get(quote.market_hash_name)
        if observation is not None and observation.lowest_listing_price is not None:
            prices[(quote.skin_id, quote.wear)] = observation.lowest_listing_price
    return evaluate_trade_up(inputs, OUTPUT_POOLS, prices, fee_rate=fee_rate)


def config_hash(fee_rate: Decimal, max_age: timedelta) -> str:
    config = {
        "contract": [[s.skin_id, str(f), str(c), n] for s, f, c, n in EXAMPLE_INPUTS],
        "currency_id": CURRENCY_ID,
        "fee_rate": str(fee_rate),
        "max_age_seconds": int(max_age.total_seconds()),
    }
    canonical = json.dumps(config, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def current_git_commit() -> str:
    """The checkout's commit, or "unknown" outside a Git checkout."""
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    commit = completed.stdout.strip()
    return commit if completed.returncode == 0 and commit else "unknown"


def inside_source_tree(path: Path) -> bool:
    """ADR-0002: runtime state never lives inside the source tree."""
    source_root = Path(__file__).resolve().parents[3]
    if not (source_root / "pyproject.toml").is_file():
        return False
    try:
        path.resolve().relative_to(source_root)
    except ValueError:
        return False
    return True


def _money(value: Decimal | None) -> str:
    return "-" if value is None else f"{CURRENCY} {value.quantize(Decimal('0.01'))}"


def _percent(value) -> str:
    return f"{to_decimal(value * 100, 1)}%"


def _age(value: timedelta) -> str:
    seconds = int(value.total_seconds())
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def run_demo(
    store: SqliteObservationStore,
    *,
    out: TextIO,
    transport: SteamTransport,
    clock: Callable[[], datetime],
    id_factory: Callable[[], str],
    fee_rate: Decimal,
    max_age: timedelta,
    evaluation_delay: timedelta,
    git_commit: str,
) -> int:
    def say(text: str = "") -> None:
        print(text, file=out)

    started_at = clock()
    inputs = example_inputs()
    needed = needed_quotes(inputs)

    say("1. Fetch and validate (Steam priceoverview connector, anonymous, " + CURRENCY + ")")
    names = [quote.market_hash_name for quote in needed] + [FAILURE_EXAMPLE_ITEM]
    width = max(len(name) for name in names)
    results = []
    for name in names:
        request = SteamPriceOverviewRequest(APP_ID, CURRENCY_ID, name, name)
        result = execute_priceoverview(
            request, transport=transport, clock=clock, id_factory=id_factory
        )
        results.append(result)
        if isinstance(result, SteamQuoteSuccess):
            quote = result.observation
            volume = "-" if quote.reported_volume is None else str(quote.reported_volume)
            say(
                f"   OK    {name:<{width}}  lowest {_money(quote.lowest_listing_price):<10}  "
                f"median {_money(quote.median_price):<10}  volume {volume}"
            )
        else:
            say(f"   FAIL  {name:<{width}}  {result.stage.value} / {result.code.value}")

    say()
    say("2. Persist (SQLite, append-only; observation and diagnostics in one transaction)")
    for result in results:
        if isinstance(result, SteamQuoteSuccess):
            store.save_quote_success(result.observation, result.normalization_diagnostics)
        else:
            store.save_fetch_failure(failure_id=id_factory(), source=SOURCE, failure=result)
    counts = store.counts()
    say(
        f"   quote_observations {counts['quote_observations']} | "
        f"normalization_diagnostics {counts['normalization_diagnostics']} | "
        f"fetch_failures {counts['fetch_failures']}"
    )

    say()
    minutes = int(max_age.total_seconds() // 60)
    say(f"3. Read back with SQL (newest quote per item) and check freshness (max age {minutes} min)")
    evaluated_at = clock() + evaluation_delay
    policy = FreshnessPolicy(max_age=max_age)
    latest: list[QuoteObservation] = []
    actionable = True
    for quote in needed:
        observation = store.latest_quote(
            source=SOURCE, canonical_item_key=quote.market_hash_name, currency=CURRENCY
        )
        if observation is None:
            actionable = False
            say(f"   {quote.market_hash_name:<{width}}  no stored quote")
            continue
        latest.append(observation)
        assessment = assess_freshness(observation.observation.observed_at, policy, evaluated_at)
        actionable = actionable and assessment.actionability is Actionability.ACTIONABLE
        say(
            f"   {quote.market_hash_name:<{width}}  {_money(observation.lowest_listing_price):<10}  "
            f"age {_age(assessment.age)}  {assessment.status.value} / {assessment.actionability.value}"
        )

    def record(status: AnalysisRunStatus) -> AnalysisRun:
        run = AnalysisRun(
            run_id=id_factory(),
            started_at=started_at,
            finished_at=max(clock(), started_at),
            status=status,
            git_commit=git_commit,
            config_hash=config_hash(fee_rate, max_age),
            connector_versions={SOURCE: CONNECTOR_VERSION},
            parser_versions={SOURCE: PARSER_VERSION},
            normalizer_versions={SOURCE: NORMALIZER_VERSION},
            engine_version=ENGINE_VERSION,
            input_observation_ids=tuple(o.observation.observation_id for o in latest),
        )
        store.save_analysis_run(run)
        return run

    result = evaluate_from_observations(inputs, needed, latest, fee_rate) if actionable else None
    if result is None or not result.complete:
        run = record(AnalysisRunStatus.FAILED)
        say()
        reason = "a quote is stale or missing" if result is None else "a price is missing"
        say(f"Not calculating: {reason}. The run fails closed; nothing is estimated.")
        say(f"   analysis run {run.run_id}: {run.status.value}")
        return EXIT_NOT_ACTIONABLE

    say()
    say(f"4. Expected value of the example contract (exact arithmetic, seller fee {_percent(fee_rate)})")
    for skin, float_value, cost, count in EXAMPLE_INPUTS:
        say(f"   input  {count} x {skin.skin_id} at float {float_value}, {_money(cost)} each")
    name_width = max(len(outcome.skin_id) for outcome in result.outcomes)
    say(f"   {'outcome':<{name_width}}  {'chance':>6}  {'float':>6}  wear  net value")
    for outcome in result.outcomes:
        say(
            f"   {outcome.skin_id:<{name_width}}  {_percent(outcome.probability):>6}  "
            f"{to_decimal(outcome.output_float, 4)!s:>6}  {outcome.wear:<4}  {_money(outcome.net_value)}"
        )
    say(
        f"   cost {_money(result.total_cost)} | expected proceeds "
        f"{_money(to_decimal(result.expected_net_proceeds, 2))} | expected profit "
        f"{_money(to_decimal(result.expected_profit, 2))}"
    )
    say(
        f"   chance of profit {_percent(result.probability_of_profit)} | worst case "
        f"{_money(result.worst_case_profit)} | best case {_money(result.best_case_profit)}"
    )

    say()
    say("5. Record the run, then replay it from the stored observations")
    run = record(AnalysisRunStatus.SUCCEEDED)
    stored_run = store.get_analysis_run(run.run_id)
    replayed_inputs = [store.get_quote(oid) for oid in stored_run.input_observation_ids]
    replayed = evaluate_from_observations(inputs, needed, replayed_inputs, fee_rate)
    say(
        f"   analysis run {run.run_id}: {run.status.value}, "
        f"{len(stored_run.input_observation_ids)} input observations, engine {run.engine_version}"
    )
    say("   replay from the database: " + ("identical result" if replayed == result else "MISMATCH"))
    return EXIT_OK if replayed == result else EXIT_NOT_ACTIONABLE


def _fee_rate_argument(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"not a decimal number: {text!r}") from None
    if not (value.is_finite() and 0 <= value < 1):
        raise argparse.ArgumentTypeError("must be a fraction from 0 up to, not including, 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m pycson.cli.demo",
        description="Offline one-shot run: fetch, validate, persist, calculate, record, replay.",
    )
    parser.add_argument(
        "--db",
        metavar="PATH",
        help="keep the SQLite database at PATH (outside the source tree); default: a temporary file",
    )
    parser.add_argument(
        "--max-age-minutes",
        type=int,
        default=DEFAULT_MAX_AGE_MINUTES,
        help="freshness limit for quotes (default: %(default)s)",
    )
    parser.add_argument(
        "--age-hours",
        type=int,
        default=0,
        help="pretend the calculation happens this many hours after the fetch, "
        "to see stale quotes stop the run",
    )
    parser.add_argument(
        "--fee-rate",
        type=_fee_rate_argument,
        default=DEFAULT_FEE_RATE,
        help="seller fee as a fraction (default: %(default)s)",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    out: TextIO | None = None,
    transport: SteamTransport | None = None,
    clock: Callable[[], datetime] | None = None,
    id_factory: Callable[[], str] | None = None,
    git_commit: str | None = None,
) -> int:
    out = sys.stdout if out is None else out
    args = build_parser().parse_args(argv)
    if args.max_age_minutes <= 0 or args.age_hours < 0:
        print("--max-age-minutes must be positive and --age-hours must not be negative", file=sys.stderr)
        return EXIT_USAGE

    path = None if args.db is None else Path(args.db)
    if path is not None and inside_source_tree(path):
        print("--db must point outside the source tree (ADR-0002: runtime state is kept apart)", file=sys.stderr)
        return EXIT_USAGE
    if path is not None and not path.parent.is_dir():
        print(f"the directory {path.parent} does not exist", file=sys.stderr)
        return EXIT_USAGE

    print("PYCSON demo: one-shot run", file=out)
    print("Offline. Replies are bundled sample responses, not market data.", file=out)
    print(file=out)

    options = dict(
        out=out,
        transport=transport or SampleTransport(),
        clock=clock or (lambda: datetime.now(timezone.utc)),
        id_factory=id_factory or (lambda: str(uuid4())),
        fee_rate=args.fee_rate,
        max_age=timedelta(minutes=args.max_age_minutes),
        evaluation_delay=timedelta(hours=args.age_hours),
        git_commit=git_commit or current_git_commit(),
    )

    if path is None:
        with tempfile.TemporaryDirectory(prefix="pycson-demo-") as directory:
            with SqliteObservationStore(Path(directory) / "evidence.sqlite3") as store:
                code = run_demo(store, **options)
        print(file=out)
        print("Database: temporary, now deleted. Pass --db PATH to keep it.", file=out)
        return code

    with SqliteObservationStore(path) as store:
        code = run_demo(store, **options)
    print(file=out)
    print(f"Database: {path}", file=out)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
