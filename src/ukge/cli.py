"""Command line: python -m ukge {ingest,forecast,backtest,site,all}."""
import argparse
import warnings


def main():
    ap = argparse.ArgumentParser(prog="ukge", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest", help="download sources and rebuild data/processed")
    p.add_argument("--refresh", action="store_true", help="re-download even if cached")
    p.add_argument("--polls-only", action="store_true", help="only refresh current polls")
    p.add_argument("--map-only", action="store_true", help="only rebuild the boundaries for the geographic maps")
    p = sub.add_parser("forecast", help="run the live forecast")
    p.add_argument("--draws", type=int, default=4000)
    p.add_argument("--no-history", action="store_true")
    p = sub.add_parser("backtest", help="forecast nine past elections")
    p.add_argument("--draws", type=int, default=2000)
    sub.add_parser("site", help="rebuild the static dashboard from outputs/")
    sub.add_parser("all", help="forecast + backtest + site")
    a = ap.parse_args()
    warnings.filterwarnings("ignore", category=FutureWarning)
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    if a.cmd == "ingest":
        from .ingest import run
        run(refresh=a.refresh, polls_only=a.polls_only, map_only=a.map_only)
    if a.cmd in ("forecast", "all"):
        from .forecast import run
        run(D=getattr(a, "draws", 4000), history=not getattr(a, "no_history", False))
    if a.cmd in ("backtest", "all"):
        from .backtest import write
        write(D=getattr(a, "draws", 2000))
    if a.cmd in ("site", "all"):
        from .site import build
        build()


if __name__ == "__main__":
    main()
