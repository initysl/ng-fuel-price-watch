"""What a run produced: plain data shared by the runner, the alerts and the flow.

Nothing here touches the database, files or the network.
"""

import datetime as dt
from dataclasses import dataclass

import pandas as pd

from pipeline.months import add_months
from pipeline.validate import Finding

LOADED, VALIDATED, FAILED = "loaded", "validated", "failed"  # VALIDATED = dry run only


@dataclass(frozen=True)
class ReportSummary:
    """The headline numbers of one report month, for the success email."""

    month: dt.date
    national_avg: float  # mean of the 37 states, which is the figure NBS publishes
    previous_avg: float | None  # same, for the month before; None if the file lacks it
    most_expensive: tuple[str, float]  # (state name, price)
    cheapest: tuple[str, float]

    @property
    def mom_pct(self) -> float | None:
        if self.previous_avg is None:
            return None
        return (self.national_avg / self.previous_avg - 1) * 100


@dataclass(frozen=True)
class FileOutcome:
    """What happened to one file."""

    file_name: str
    report_month: dt.date
    status: str  # LOADED, VALIDATED or FAILED
    rows_loaded: int = 0
    findings: tuple[Finding, ...] = ()  # the WARNs of a loaded file
    summary: ReportSummary | None = None
    error: str | None = None  # why a failed file failed


@dataclass(frozen=True)
class RunResult:
    outcomes: tuple[FileOutcome, ...]

    @property
    def loaded(self) -> tuple[FileOutcome, ...]:
        return tuple(o for o in self.outcomes if o.status == LOADED)

    @property
    def failed(self) -> tuple[FileOutcome, ...]:
        return tuple(o for o in self.outcomes if o.status == FAILED)

    @property
    def ok(self) -> bool:
        return not self.failed


def summarise_report(
    states: pd.DataFrame, month: dt.date, state_names: dict[str, str]
) -> ReportSummary:
    """Headline numbers from the transformed state rows. ``state_names`` maps code -> name."""
    current = states[states["price_month"] == month]
    previous = states[states["price_month"] == add_months(month, -1)]
    prices = current["avg_price_ngn"].to_numpy()

    def pick(i: int) -> tuple[str, float]:
        code = current["state_code"].iloc[i]
        name = state_names.get(code)
        return (code if name is None else name), float(prices[i])

    return ReportSummary(
        month=month,
        national_avg=float(current["avg_price_ngn"].mean()),
        previous_avg=None if previous.empty else float(previous["avg_price_ngn"].mean()),
        most_expensive=pick(int(prices.argmax())),
        cheapest=pick(int(prices.argmin())),
    )
