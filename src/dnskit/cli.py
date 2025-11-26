"""Main CLI entry point for dnskit."""

import argparse
import sys

from dnskit import __version__
from dnskit.commands import compare, propagation


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="dnskit",
        description="A DNS toolkit for zone comparison and propagation checking",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # propagation command
    prop_parser = subparsers.add_parser(
        "propagation",
        help="Check DNS delegation propagation across public resolvers",
        description="Check DNS delegation propagation across public resolvers",
    )
    prop_parser.add_argument(
        "--domain", required=True, help="Zone apex, e.g. example.com."
    )
    prop_parser.add_argument(
        "--old-ns",
        required=True,
        help="Comma-separated OLD authoritative NS names",
    )
    prop_parser.add_argument(
        "--new-ns",
        required=True,
        help="Comma-separated NEW authoritative NS names",
    )
    prop_parser.add_argument(
        "--check-records",
        default=None,
        help='Optional spec: "@,A;@,MX;google._domainkey,TXT"',
    )
    prop_parser.add_argument(
        "--extra-resolvers",
        default=None,
        help="Comma-separated extra recursive resolver IPs to sample",
    )

    # compare command
    cmp_parser = subparsers.add_parser(
        "compare",
        help="Compare DNS records between old and new DNS servers",
        description="Compare DNS records between old and new DNS servers",
    )
    cmp_parser.add_argument(
        "--zone-file", required=True, help="Path to BIND zone file"
    )
    cmp_parser.add_argument(
        "--origin", required=True, help="Zone origin, e.g. example.com."
    )
    cmp_parser.add_argument(
        "--new-ip",
        default="205.251.195.175",
        help="New authoritative IP to query (default: 205.251.195.175)",
    )
    cmp_parser.add_argument(
        "--old-ns",
        default=None,
        help="Comma-separated resolvers for old DNS (default: system resolvers)",
    )
    cmp_parser.add_argument(
        "--types",
        default=None,
        help="Comma-separated list of types to include, e.g. A,MX,TXT",
    )
    cmp_parser.add_argument(
        "--skip-types",
        default="SOA",
        help="Comma-separated list of types to skip (default: SOA)",
    )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 1

    if args.command == "propagation":
        propagation.main(args)
    elif args.command == "compare":
        compare.main(args)

    return 0


if __name__ == "__main__":
    sys.exit(main())
