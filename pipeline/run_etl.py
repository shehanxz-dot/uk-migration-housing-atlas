"""CLI entrypoint for the UK Migration, Housing & Local Impact Atlas ETL pipeline.

Usage:
    python -m pipeline.run_etl --seed
    python -m pipeline.run_etl --all
    python -m pipeline.run_etl --connector small_boats
"""

from __future__ import annotations

import argparse
import logging
import sys

from pipeline.connectors import CONNECTOR_REGISTRY
from pipeline.db import get_connection
from pipeline.seed_sample_snapshot import seed_database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("pipeline.run_etl")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run UK Migration, Housing & Local Impact Atlas ETL pipeline."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--seed",
        action="store_true",
        help="Idempotently seed the offline sample snapshot across 12 UK councils.",
    )
    group.add_argument(
        "--all",
        action="store_true",
        help="Run all registered official UK data connectors sequentially.",
    )
    group.add_argument(
        "--connector",
        choices=sorted(CONNECTOR_REGISTRY.keys()),
        help="Run a single named connector.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.seed:
        counts = seed_database()
        logger.info("Seed completed successfully.")
        for table, count in counts.items():
            print(f"  {table}: {count}")
        return 0

    with get_connection(run_migrations=True) as conn:
        if args.connector:
            connector = CONNECTOR_REGISTRY[args.connector]()
            rows = connector.run(conn)
            logger.info("Connector '%s' completed (%d rows).", args.connector, rows)
            return 0

        if args.all:
            total = 0
            for name, cls in CONNECTOR_REGISTRY.items():
                logger.info("Running connector: %s", name)
                rows = cls().run(conn)
                total += rows
            logger.info("All connectors completed (%d total rows).", total)
            return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
