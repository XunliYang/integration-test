"""Entrypoint of the Compose sample services: write the ``a2a-t-sample/.env`` of the service, then run its command.

Usage: python -m a2at.sample_env --env-dir /sample [--registry-host H] [--server-host H] [--language en-US] -- python -m ...
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from a2at.samples import sample_env_text


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-dir", type=Path, required=True, help="the a2a-t-sample directory the samples read .env from")
    parser.add_argument("--registry-host", default="127.0.0.1")
    parser.add_argument("--server-host", default="127.0.0.1")
    parser.add_argument("--language", default="en-US")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        sys.exit("no command given after --")
    env_path = args.env_dir / ".env"
    env_path.write_text(sample_env_text(args.registry_host, args.server_host, args.language), encoding="utf-8", newline="\n")
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
