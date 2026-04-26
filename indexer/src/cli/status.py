"""Print embedding_runs counts for an experiment plus the current live state."""

import argparse
import asyncio

import psycopg
from psycopg.rows import dict_row

from src.config import Settings, setup_logging
from src.database import DatabaseManager


async def status(args: argparse.Namespace, settings: Settings) -> None:
    experiment = args.experiment or settings.active_experiment
    db = DatabaseManager(settings.database_url)

    summary = await db.run_summary(experiment)
    print(f"Experiment runs ({experiment}):")
    print(f"  total:       {summary.get('total', 0)}")
    for key in ("pending", "processing", "processed", "failed"):
        print(f"  {key:11} {summary.get(key, 0)}")

    # Live state sits on source_files.
    async with await psycopg.AsyncConnection.connect(settings.database_url) as conn:
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT embedding_status, live_experiment, COUNT(*) AS count
                FROM source_files
                GROUP BY embedding_status, live_experiment
                ORDER BY embedding_status, live_experiment
                """
            )
            rows = await cur.fetchall()

    print("\nLive (source_files.embedding_*):")
    if not rows:
        print("  (no source_files rows)")
        return
    for row in rows:
        live = row["live_experiment"] or "—"
        print(f"  {row['embedding_status']:11} live_experiment={live:<20} count={row['count']}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="indexer status",
        description="Show embedding_runs counts and current live state.",
    )
    parser.add_argument("--experiment", default=None)
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()
    setup_logging(args.log_level)
    asyncio.run(status(args, Settings()))


if __name__ == "__main__":
    main()
