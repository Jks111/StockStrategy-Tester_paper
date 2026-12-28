import argparse
import errno
import json
import threading
import time
import webbrowser
from pathlib import Path

from . import machine, paper_worker
from .data.synthetic import build_sample
from .instance import InstanceInUse
from .paper_basket import PaperBasket
from .server import create_server
from .storage import STATE, Store


def main():
    parser = argparse.ArgumentParser(description="Local stock strategy research; no live orders")
    commands = parser.add_subparsers(dest="command")
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--open", action="store_true")
    serve.add_argument("--keep-running", action="store_true",
                       help="Keep the server and workers running after the last dashboard closes")
    serve.add_argument("--monitor-export", action="store_true",
                       help="Publish a filtered paper snapshot to var/monitor. Opens no ports.")
    commands.add_parser("sample")
    experiment = commands.add_parser("spy-open-close", help="Simulate the SPY timing experiment")
    source = experiment.add_mutually_exclusive_group(required=True)
    source.add_argument("--download", action="store_true", help="Fetch 2017–2025 SPY SIP daily bars")
    source.add_argument("--dataset", help="Replay a cached QuantLab SPY SIP daily dataset")
    worker = commands.add_parser("paper-worker", help="Observe completed bars once")
    action = worker.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--configure", nargs="+", metavar="TICKER", help="Set the watchlist using spaces or commas"
    )
    action.add_argument("--once", action="store_true", help="Process the current configuration")
    worker.add_argument("--start", metavar="YYYY-MM-DD", help="First US session to record")
    worker.add_argument("--feed", choices=["iex", "sip"], help="Alpaca market data feed")
    worker.add_argument("--state-dir", type=Path, default=STATE, help="QuantLab state directory")
    one_share = commands.add_parser("paper-share", help="Submit or check a one-share Alpaca paper buy")
    one_share.add_argument("symbol")
    one_share.add_argument("--request-id", required=True, help="Reuse this ID to check the same order")
    one_share.add_argument("--submit", action="store_true", help="Authorize one share on Alpaca Paper")
    args = parser.parse_args()
    if args.command == "spy-open-close":
        from .spy_open_close import run

        try:
            print(run(Store(), args.dataset))
        except ValueError as error:
            experiment.exit(1, f"{error}\n")
        return
    if args.command == "paper-worker":
        if args.configure is not None and not (args.start and args.feed):
            worker.error("--configure requires --start and --feed")
        if args.once and (args.start or args.feed):
            worker.error("--start and --feed apply to --configure")
        if args.once and not machine.paper_enabled():
            worker.exit(1, f"{machine.DISABLED}\n")
        store = Store(args.state_dir)
        try:
            if args.configure is not None:
                version = paper_worker.configure(store, args.configure, args.feed, args.start)
                result = (
                    {"symbols": version}
                    if isinstance(version, dict)
                    else {"config_version": version}
                )
            else:
                result = paper_worker.run_once(store)
        except ValueError as error:
            worker.exit(1, f"{error}\n")
        print(json.dumps(result, indent=2))
        return
    if args.command == "sample":
        print(json.dumps(build_sample(Store()), indent=2))
        return
    if args.command == "paper-share":
        try:
            if args.submit:
                machine.require_paper()
            result = PaperBasket(Store()).one_share(
                args.symbol.upper(), args.request_id, submit=args.submit
            )
        except ValueError as error:
            one_share.exit(1, f"{error}\n")
        print(json.dumps(result, indent=2))
        return
    port = getattr(args, "port", 8765)
    store = Store()
    keep_running = getattr(args, "keep_running", False)
    deadline = time.monotonic() + 20
    while True:
        try:
            server = create_server(port, store, keep_running=keep_running)
            break
        except InstanceInUse as error:
            # A quick relaunch should load fresh code, not reopen the process
            # that is waiting out the last tab's refresh grace period.
            running_port = error.running_port(timeout=0.5)
            if running_port is not None:
                if getattr(args, "monitor_export", False):
                    parser.exit(1, "Cannot enable monitor export on an existing instance.\n")
                url = f"http://127.0.0.1:{running_port}"
                print(f"QuantLab is already running at {url}.")
                if getattr(args, "open", False):
                    webbrowser.open(url)
                return
            if time.monotonic() >= deadline:
                parser.exit(1, "QuantLab is starting or shutting down. Try again shortly.\n")
        except OSError as error:
            if error.errno != errno.EADDRINUSE and getattr(error, "winerror", None) != 10048:
                raise
            parser.exit(1, f"Port {port} is occupied. Close the other server or choose a free port.\n")
    url = f"http://127.0.0.1:{server.server_port}"
    exporter = None
    try:
        if getattr(args, "monitor_export", False):
            from .monitor_export import Publisher

            exporter = Publisher(server.basket)
            exporter.start()
        if not store.datasets():
            print("Generating clearly labelled synthetic starter datasets...", flush=True)
            build_sample(store)
        print(f"QuantLab at {url} - research-only. Ctrl+C to stop.", flush=True)
        if not keep_running:
            print("Closing the last dashboard tab stops the server and workers.", flush=True)
        if getattr(args, "open", False):
            threading.Timer(0.7, lambda: webbrowser.open(url)).start()
        while True:
            try:
                server.serve_forever()
                break
            except KeyboardInterrupt:
                warnings = server.basket.stop_warnings()
                if not warnings:
                    break
                print("\nWARNING: " + " ".join(warnings), flush=True)
                try:
                    if input("Stop QuantLab anyway? [y/N] ").strip().lower() in ("y", "yes"):
                        break
                except EOFError:
                    break
                print("QuantLab continues running.", flush=True)
    finally:
        if exporter:
            exporter.close()
        server.server_close()
