#!/usr/bin/env python3
"""cwai-session CLI for listing, inspecting, resuming, and deleting sessions."""

import argparse
import sys
from session_manager import SessionManager


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cwai-session", description="Manage Code With AI terminal sessions")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("list", help="List saved sessions")
    sub.add_parser("latest", help="Show latest session")
    p_info = sub.add_parser("info", help="Show session details")
    p_info.add_argument("session_id")
    p_res = sub.add_parser("resume", help="Resume a session")
    p_res.add_argument("session_id", nargs="?")
    p_del = sub.add_parser("delete", help="Delete a session")
    p_del.add_argument("session_id")
    p_del.add_argument("--yes", action="store_true", help="Confirm deletion")

    args = parser.parse_args(argv)
    sm = SessionManager()
    if args.cmd == "list":
        for s in sm.list_sessions():
            print(f"{s.session_id} | {s.status} | model={s.active_model} | {s.project_dir}")
        return 0
    if args.cmd == "latest":
        s = sm.latest()
        print(s.session_id if s else "No sessions")
        return 0
    if args.cmd == "info":
        s = sm.load(args.session_id)
        print(s if s else f"Session not found: {args.session_id}")
        return 0 if s else 1
    if args.cmd == "delete":
        ok = sm.delete(args.session_id, confirmed=args.yes)
        print("Deleted" if ok else "Not found")
        return 0 if ok else 1
    s = sm.load(args.session_id) if getattr(args, "session_id", None) else sm.latest()
    if not s:
        print("No session found to resume.")
        return 1
    print(f"Resuming {s.session_id} (model={s.active_model}, effort={s.reasoning_effort}, project={s.project_dir})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
