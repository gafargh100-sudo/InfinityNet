"""INFINITY NET command dispatcher; standard library only, no Mozilla Mach."""
import argparse
import platform
import runpy
from pathlib import Path
from infinitynet import __version__

ROOT = Path(__file__).resolve().parent.parent


def build_parser():
    parser = argparse.ArgumentParser(prog="infinitynet", description="Independent network platform tools")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="show local runtime and project status")
    commands.add_parser("netcheck", help="run the existing read-only network diagnostics")
    agent = commands.add_parser("agent", help="run the secure read-only Android/Linux device agent")
    agent.add_argument("agent_args", nargs=argparse.REMAINDER)
    gateway = commands.add_parser("gateway-agent", help="enroll and monitor a physical gateway")
    gateway.add_argument("gateway_args", nargs=argparse.REMAINDER)
    commands.add_parser("help", help="show command help")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "help":
        parser.print_help()
        return 0
    if args.command == "agent":
        from infinitynet.agent import main as agent_main
        return agent_main(args.agent_args)
    if args.command == "gateway-agent":
        from infinitynet.gateway_agent import main as gateway_agent_main
        return gateway_agent_main(args.gateway_args)
    if args.command == "status":
        print("INFINITY NET", __version__)
        print("Platform:", platform.platform())
        print("Python:", platform.python_version())
        print("Project root:", ROOT)
        print("Command engine: native Python; no Mozilla tools required")
        print("Gateway enforcement: not available through this CLI")
        return 0
    if args.command == "netcheck":
        diagnostic = ROOT / "scripts" / "netcheck.py"
        if not diagnostic.is_file():
            print("Diagnostic script is missing:", diagnostic)
            return 2
        runpy.run_path(str(diagnostic), run_name="__main__")
        return 0
    parser.error("unimplemented command")
