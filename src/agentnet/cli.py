"""Command line entry point."""

import argparse
import dataclasses
import sys
import time
import webbrowser

import uvicorn

from agentnet import analytics, verify
from agentnet.agents.llm import LLMError, make_llm
from agentnet.agents.planner import NoPartnerError
from agentnet.attacks import bad_work, fake_reviews, impersonation
from agentnet.config import Settings
from agentnet.errors import Refused
from agentnet.network.app import create_app, operator_token
from agentnet.scenarios import surprise_check, teamwork
from agentnet.scenarios.output import print_report, show_path
from agentnet.scenarios.runtime import Runtime

ATTACKS = {
    "impersonation": impersonation.run,
    "fake-reviews": fake_reviews.run,
    "bad-work": bad_work.run,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agentnet")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="start an empty network and its dashboard")
    serve.add_argument("--port", type=int, default=8000)

    run = argparse.ArgumentParser(add_help=False)
    run.add_argument("--llm", choices=["ollama", "scripted"], help="overrides AGENTNET_LLM")
    run.add_argument("--port", type=int, default=0, help="default: any free port")
    run.add_argument("--delay", type=float, default=0, help="slow down scripted replies (seconds)")
    run.add_argument("--keep-open", action="store_true", help="leave the dashboard running")

    commands.add_parser("demo", parents=[run], help="three agents make one worksheet")
    commands.add_parser("surprise-check", parents=[run], help="newcomers get checked in secret")

    check = commands.add_parser("verify", help="check every point of the brief, with evidence")
    check.add_argument("--llm", choices=["ollama", "scripted"], help="overrides AGENTNET_LLM")

    pages = commands.add_parser("analytics", help="make one page about every saved run")
    pages.add_argument("--no-open", action="store_true", help="do not open it in the browser")

    attack = commands.add_parser("attack", parents=[run], help="run one attack")
    attack.add_argument("name", choices=ATTACKS)
    attack.add_argument(
        "--style", choices=["wrong", "poor", "subtle"], default="wrong", help="bad-work only"
    )
    return parser


def run_name(args: argparse.Namespace) -> str:
    """Name a run, and its folder, after its command."""
    if args.command != "attack":
        return args.command
    return f"attack-{args.name}" + (f"-{args.style}" if args.name == "bad-work" else "")


def run_scenario(args: argparse.Namespace, runtime: Runtime) -> None:
    if args.command == "demo":
        teamwork.run(runtime)
    elif args.command == "surprise-check":
        surprise_check.run(runtime)
    else:
        options = {"style": args.style} if args.name == "bad-work" else {}
        report = ATTACKS[args.name](runtime, **options)
        runtime.finish(report=report)
        print_report(report)


def serve(settings: Settings, port: int) -> None:
    app = create_app(settings.data_dir)
    print(f"Saved in:  {show_path(settings.data_dir)}")
    print(f"Dashboard: http://127.0.0.1:{port}/#token={operator_token(settings.data_dir)}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def show_analytics(settings: Settings, open_page: bool) -> None:
    path, read, skipped = analytics.write_page(settings.data_dir)
    print(f"Read {read} runs and skipped {skipped}.\nSaved in: {show_path(path)}")
    if open_page:
        webbrowser.open(path.resolve().as_uri())


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings()
    if args.command == "serve":
        serve(settings, args.port)
        return 0
    if args.command == "analytics":
        show_analytics(settings, not args.no_open)
        return 0

    if args.llm:
        settings = dataclasses.replace(settings, llm=args.llm)
    try:
        if args.command == "verify":
            return 0 if verify.run(settings) else 1
        llm = make_llm(settings, args.delay)
        with Runtime(settings.data_dir, run_name(args), llm, args.port) as runtime:
            print(f"AI model:  {llm.name}\nSaved in:  {show_path(runtime.dir)}")
            print(f"Dashboard: {runtime.dashboard_url}\n", flush=True)
            failure = None
            try:
                run_scenario(args, runtime)
            except (LLMError, NoPartnerError, Refused) as error:
                failure = error
                runtime.finish("stopped early", note=str(error))
                print(f"\nStopped early: {error}", file=sys.stderr)
            if args.keep_open:
                print("\nThe dashboard stays open. Press Ctrl+C to finish.", flush=True)
                while True:
                    time.sleep(1)
            return 1 if failure else 0
    except KeyboardInterrupt:
        return 0
    except (LLMError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
