"""Command-line interface for sql-join-guard."""

from __future__ import annotations

import argparse
import json
import sys

from .analyzer import analyze


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sql-join-guard",
        description="Catch SQL JOIN mistakes that silently change results: "
                    "LEFT JOIN cancelled by WHERE, missing ON, cartesian "
                    "products, and more. Offline, no database needed.",
    )
    parser.add_argument("query", nargs="*", help="SQL query to check")
    parser.add_argument("--file", "-f", help="read SQL from a file")
    parser.add_argument("--json", action="store_true",
                        help="machine-readable JSON output (for scripts/agents)")
    parser.add_argument("--strict", action="store_true",
                        help="exit 1 on warnings too, not only errors")
    args = parser.parse_args(argv)

    if args.file:
        try:
            with open(args.file, encoding="utf-8") as fh:
                sql = fh.read()
        except OSError as exc:
            print(f"sql-join-guard: cannot read {args.file}: {exc}", file=sys.stderr)
            return 2
    elif args.query:
        sql = " ".join(args.query)
    elif not sys.stdin.isatty():
        sql = sys.stdin.read()
    else:
        parser.print_help()
        return 2

    if not sql.strip():
        print("sql-join-guard: no SQL given", file=sys.stderr)
        return 2

    findings = analyze(sql)

    if args.json:
        print(json.dumps([f.to_dict() for f in findings], indent=2))
    elif not findings:
        print("OK - no JOIN mistakes found.")
    else:
        for f in findings:
            print(f"line {f.line} [{f.rule} {f.severity}] {f.title}")
            print(f"  Why: {f.why}")
            print(f"  Fix: {f.fix}")
        errors = sum(1 for f in findings if f.severity == "error")
        print(f"\n{len(findings)} finding(s), {errors} error(s).")

    if any(f.severity == "error" for f in findings):
        return 1
    if args.strict and findings:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
