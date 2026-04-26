"""Indexer CLI dispatcher — execs the chosen subcommand."""

import os
import sys

COMMANDS = {"embed-pending", "query", "query-ipc", "status", "promote"}

HELP = (
    "usage: indexer {embed-pending|query|query-ipc|status|promote} [args...]\n"
    "Run `indexer <command> --help` for command-specific options."
)


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] in {"-h", "--help"}:
        print(HELP)
        sys.exit(0 if len(sys.argv) >= 2 else 2)
    cmd = sys.argv[1]
    if cmd not in COMMANDS:
        print(f"unknown command: {cmd}\n{HELP}", file=sys.stderr)
        sys.exit(2)
    module = f"src.cli.{cmd.replace('-', '_')}"
    os.execvp(sys.executable, [sys.executable, "-m", module, *sys.argv[2:]])


if __name__ == "__main__":
    main()
