#!/usr/bin/env python3
"""Seed a disposable Spark Forest using the local kernel or the project's Docker image."""
import argparse
from contextlib import ExitStack
from importlib.util import find_spec
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "spark-forest:2.4.0"
PHRASES = {"lichen-tint": "honeyglow means turn amber"}


def outside_state(target):
    directory = target.expanduser().resolve()
    state = (ROOT / "state").resolve()
    # samefile also catches aliases on case-insensitive filesystems.
    if directory.is_relative_to(state) or (state.exists() and any(
            p.exists() and p.samefile(state) for p in (directory, *directory.parents))):
        raise ValueError("--dir must be outside the project's state/ directory")
    return directory


def save_directory(target):
    if target is None:
        # tempfile probes its candidates with a write, so check overrides first.
        for key in ("TMPDIR", "TEMP", "TMP"):
            if os.environ.get(key):
                outside_state(Path(os.environ[key]))
        target = Path(tempfile.mkdtemp(prefix="spark-playtest-"))
    directory = outside_state(target)
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError(f"--dir must be a new or empty directory ({directory})")
    return directory


def docker(directory, mount, *options):
    # server.py always opens /forest/state/local. Hide the rest of the host saves.
    return ["docker", "run", "--rm", "--platform", "linux/amd64", "--pull=never",
            "-v", f"{ROOT}:/forest:ro", "--tmpfs", "/forest/state",
            "-v", f"{directory}:{mount}", "-w", "/forest", *options, IMAGE, "python", "-Bu"]


def visit(game, args):
    def move(action, **body):
        return game.Dialogue(ref).respond(action, body)

    def finish(answer):
        if "issue" not in answer:
            raise ValueError(answer["reply"])
        game.PENDING.join()
        receipt = game.forest(ref, issue=answer["issue"])["receipt"]
        if not receipt.get("changed"):
            raise ValueError(receipt["line"])
        return receipt

    entry = game.enter(args.campsite)
    if "mark" not in entry:
        raise ValueError(entry["reply"])
    ref = game.at(entry["mark"])
    # Only words act, so the campsite needs its own for putting the fire out.
    move("confirm", **move("say", text="hush means put out the fire"), try_now=False)
    finish(move("say", text="spark", source="input"))

    cast = None
    if args.phrase:
        review = move("say", text=args.phrase, source="input", visual=True)
        if not review.get("confirm"):
            raise ValueError(review["reply"])
        if review.get("demonstration") != {"lichen": "amber"}:
            raise ValueError(f"--phrase must produce the {args.condition} effect")
        cast = finish(move("confirm", **review, try_now=True))
        if not cast.get("learned"):
            raise ValueError("The spell was not learned and tried here.")

    if args.mode == "async":
        finish(move("say", text="hush", source="input"))

    view = game.forest(mark=entry["mark"])
    site, = view["campsites"]
    memory = view["arrival_memory"]
    if cast:
        if not memory or memory["words"] != cast["spell"] or memory["trace"] != f"{cast['id']}:lichen":
            raise ValueError("The spell left no matching arrival memory.")
    hearth = "doused" if site.get("doused") else site["fire"]
    if hearth != ("doused" if args.mode == "async" else "burning"):
        raise ValueError(f"Unexpected hearth state {hearth}")
    print(f"Campsite  {site['title']} (mark {site['mark']})")
    print(f"Hearth    {hearth} · lichen {site.get('lichen', 'green')}")
    if cast:
        print(f"Phrase    {memory['words']} means {review['definition']}")


def seed(directory, args):
    import game
    from world import World, claim_save

    with ExitStack() as resources:
        resources.callback(os.close, claim_save(directory))
        game.start(World(directory))
        resources.callback(game.stop)
        visit(game, args)


def main(worker=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--condition", required=True, choices=("control", *PHRASES))
    parser.add_argument("--mode", choices=("same-session", "async"), default="same-session",
                        help="Leave the fire burning (default) or douse it for a later visit")
    parser.add_argument("--dir", type=Path, help="New or empty save directory (default is temporary)")
    parser.add_argument("--campsite", default="mossglade", help="Campsite name (default mossglade)")
    parser.add_argument("--phrase", help="Spell name or full 'name means effect' lesson for the selected condition")
    args = parser.parse_args()
    default = PHRASES.get(args.condition)
    if args.phrase is None:
        args.phrase = default
    else:
        args.phrase = " ".join(args.phrase.split())
        if not default or not args.phrase:
            parser.error("--phrase needs a spell name and a non-control condition")
        if " means " not in args.phrase.lower():
            args.phrase += " means " + default.partition(" means ")[2]
    try:
        directory = save_directory(args.dir)
        if worker or find_spec("memory_kernel"):
            seed(directory, args)
        else:
            command = docker(directory, "/playtest", "--network", "none")
            subprocess.run([*command, "-c", "from scripts.seed_playtest import main; main(worker=True)",
                            *sys.argv[1:], "--dir=/playtest"], check=True)
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))

    if not worker:
        print(f"Save      {directory}")
        launch = docker(directory, "/forest/state/local", "-p", "127.0.0.1:8787:8787")
        print("Launch at http://127.0.0.1:8787/")
        print(shlex.join([*launch, "server.py"]))


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))
    main()
