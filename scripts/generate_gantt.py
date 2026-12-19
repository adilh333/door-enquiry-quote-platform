#!/usr/bin/env python3
"""Generate a simple Gantt chart image for the KTP-style project plan."""

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from datetime import datetime, timedelta

TASKS = [
    ("Mobilise and personal development plan", "2026-01-05", 21),
    ("Process mapping and requirements", "2026-01-19", 42),
    ("Data repository and quality checks", "2026-02-16", 49),
    ("Secure portals, auth and APIs", "2026-03-02", 70),
    ("AI enquiry assistant and guardrails", "2026-04-13", 56),
    ("Quotation workflow and audit trail", "2026-05-11", 42),
    ("Dashboards and operational indicators", "2026-06-08", 42),
    ("Forecasting and decision support", "2026-07-06", 49),
    ("Staged testing and pilot", "2026-08-17", 42),
    ("Version 1 controlled release", "2026-09-21", 28),
    ("Training and knowledge transfer", "2026-10-05", 42),
    ("Version 2 improvements and evaluation", "2026-11-02", 56),
    ("Final report and dissemination", "2026-12-14", 28),
]


def main() -> None:
    fig, ax = plt.subplots(figsize=(12, 7))
    colours = plt.cm.YlGnBu_r([0.25 + 0.5 * i / len(TASKS) for i in range(len(TASKS))])
    for index, (name, start, duration) in enumerate(TASKS):
        start_dt = datetime.fromisoformat(start)
        ax.barh(
            index,
            duration,
            left=start_dt,
            height=0.55,
            color=colours[index],
            edgecolor="#1c2b24",
        )
    ax.set_yticks(range(len(TASKS)))
    ax.set_yticklabels([t[0] for t in TASKS], fontsize=8)
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.set_xlabel("Indicative 24-month KTP timeline (synthetic planning example)")
    ax.set_title("Door enquiry and quote platform — project Gantt")
    fig.autofmt_xdate()
    fig.tight_layout()
    out = Path(__file__).resolve().parents[1] / "docs" / "gantt.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=140)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
