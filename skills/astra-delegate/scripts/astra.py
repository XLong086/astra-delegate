"""Astra Delegate command line. Accept private request bodies only on stdin."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

# Keep the bundled modules discoverable under python -I without reading the cwd.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kit import VERSION, evaluate, memory, resolve, vault  # noqa: E402
from kit.fields import Invalid, identifier, pack_bytes, read, require, shape, unpack  # noqa: E402

NO_VAULT = ("demo", "preview", "try", "validate", "replay", "compare", "stamp", "verify")
QUERIES = (
    "status",
    "list",
    "explain",
    "decide",
    "inspect-import",
    "export",
    "report",
    "inspect-forget",
)
CHANGES = ("propose", "approve", "suspend", "resume", "forget", "import", "seal", "mark", "clear")


def local(args, stream):
    if args.command == "demo":
        return resolve.demo()
    if args.command in ("stamp", "verify"):
        if args.command == "verify":
            require(re.fullmatch(r"[0-9a-f]{64}", args.expected or ""), "Supply --expected SHA256.")
        digest = hashlib.sha256()
        size = 0
        while True:
            block = stream.read(65536)
            if not block:
                break
            digest.update(block)
            size += len(block)
        require(size, "Empty artifact.")
        value = digest.hexdigest()
        if args.command == "verify":
            require(value == args.expected, "Artifact changed. Review this version again.")
        return {"sha256": value, "bytes": size, "type": "byte_identity_only"}
    req = read(stream, 131072 if args.command == "try" else 65536)
    if args.command == "validate":
        cards = unpack(req)
        return {"format": req["format"], "cards": len(cards)}
    if args.command == "try":
        shape(req, "bundle task")
        shape(req["task"], "project domain axis context mandate", "reserved instruction best")
        scope = identifier(req["task"]["project"])
        cards = [
            dict(c, project=scope, id="p" + str(i), state="active")
            for i, c in enumerate(unpack(req["bundle"]), 1)
        ]
        return {"simulation": True, "saved": False, **resolve.decide(cards, req["task"])}
    return {"preview": memory.preview, "replay": evaluate.replay, "compare": evaluate.compare}[
        args.command
    ](req)


def execute(args, stream):
    action = args.command
    require(action == "verify" or args.expected is None, "--expected belongs to verify.")
    if action in NO_VAULT:
        require(
            args.vault is None and args.owner is None and args.rev is None,
            "This command does not use a vault.",
        )
        return local(args, stream)
    require(args.vault and args.owner, "Supply both --vault ABSOLUTE_PATH and --owner ALIAS.")
    require(
        (action in CHANGES) == (args.rev is not None),
        "Supply --rev for updates only, using the revision from status.",
    )
    limit = 131072 if action in ("import", "inspect-import") else 65536
    req = {} if action in ("status", "init") else read(stream, limit)
    with vault.transaction(
        args.vault, args.owner, init=action == "init", revision=args.rev
    ) as data:
        if action in ("status", "init"):
            result = {
                "version": VERSION,
                "events": len(data["events"]),
                "cards": len(data["cards"]),
                "trials": len(data["trials"]),
            }
        elif action == "decide":
            result = resolve.decide(data["cards"].values(), req)
        elif action in ("seal", "mark", "report"):
            result = getattr(evaluate, action)(data, req)
        elif action == "inspect-forget":
            result = {"would_remove": memory.forget(data, req)}
        else:
            result = memory.route(data, action, req)
    # Export is the only stream that can become a portable file.
    if action != "export":
        result["revision"] = data["revision"]
    return result


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. Use --help. Supply JSON on stdin.\n")


def main():
    parser = Parser(
        description=__doc__,
        allow_abbrev=False,
        epilog=(
            "Start with 'demo'. Read references/commands.md for exact request shapes. "
            "Use a new private vault directory outside every checkout."
        ),
    )
    parser.add_argument("command", choices=NO_VAULT + ("init",) + QUERIES + CHANGES)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--vault", metavar="ABSOLUTE_PATH")
    parser.add_argument("--owner", metavar="LOCAL_ALIAS")
    parser.add_argument("--rev", type=int, metavar="REVISION")
    parser.add_argument("--expected", metavar="SHA256")
    args = parser.parse_args()
    try:
        result = execute(args, sys.stdin.buffer)
        if args.command == "export":
            # No trailing bytes, so even a full-size bundle opens in the workshop.
            sys.stdout.buffer.write(pack_bytes(result))
        else:
            sys.stdout.buffer.write(
                (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            )
        return 0
    except Invalid as error:
        message = str(error)
    except FileExistsError:
        message = "Path exists. Refusing to overwrite. Choose a new vault path."
    except FileNotFoundError:
        message = "Path or vault missing. Check the selected location."
    except BlockingIOError:
        message = "Vault is busy. Re-read status before retrying."
    except (OSError, TypeError, ValueError, KeyError, OverflowError, RecursionError):
        message = (
            "Invalid data or unavailable storage. Inspect the selected input and local permissions."
        )
    print(json.dumps({"error": message}), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
