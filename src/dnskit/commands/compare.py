"""
Compare DNS records between old and new DNS servers.

Parses a zone file to discover which (name, type) pairs to check,
then queries both old and new resolvers to find differences.
"""

import argparse
import sys
from collections import defaultdict

import dns.exception
import dns.rdatatype
import dns.resolver
import dns.zone
from rich.console import Console
from rich.table import Table
from rich.text import Text

DEFAULT_SKIP_TYPES = {"SOA"}


def normalize_rdata(rdtype: str, rdata_text: str) -> str:
    """
    Normalize rdata to reduce false diffs.
    - Strip extra spaces
    - For TXT, remove surrounding quotes per-chunk, keep internal ordering
    """
    t = " ".join(rdata_text.split())

    if rdtype == "TXT":
        chunks = []
        in_quote = False
        buf = ""
        for ch in t:
            if ch == '"':
                in_quote = not in_quote
                if not in_quote:
                    chunks.append(buf)
                    buf = ""
            elif in_quote:
                buf += ch
        if chunks:
            return '"' + "".join(chunks) + '"'
        return t

    return t


def fetch_rrset(
    name: str, rdtype: str, resolver: dns.resolver.Resolver
) -> list[str]:
    """
    Return a sorted list of normalized rdata strings for (name, type).
    Empty list if NXDOMAIN/NoAnswer/timeout.
    """
    try:
        ans = resolver.resolve(name, rdtype, raise_on_no_answer=False)
        if ans.rrset is None:
            return []
        out = []
        for rdata in ans.rrset:
            out.append(normalize_rdata(rdtype, rdata.to_text()))
        return sorted(out)
    except (
        dns.resolver.NXDOMAIN,
        dns.resolver.NoAnswer,
        dns.resolver.NoNameservers,
        dns.exception.Timeout,
    ):
        return []
    except Exception as e:
        print(f"[warn] error querying {name} {rdtype}: {e}", file=sys.stderr)
        return []


def build_resolver(
    nameservers: list[str] | None = None, timeout: float = 2.5
) -> dns.resolver.Resolver:
    r = dns.resolver.Resolver(configure=True)
    if nameservers:
        r.nameservers = nameservers
    r.timeout = timeout
    r.lifetime = timeout
    return r


def parse_zone(
    zone_file: str,
    origin: str,
    limit_types: set[str] | None = None,
    skip_types: set[str] | None = None,
) -> list[tuple[str, str]]:
    """
    Parse zone file and produce a sorted list of (fqdn, rdtype_str).
    """
    z = dns.zone.from_file(zone_file, origin=origin, relativize=False)

    records = set()
    for name, node in z.nodes.items():
        fqdn = str(name)
        for rdataset in node.rdatasets:
            rdtype = dns.rdatatype.to_text(rdataset.rdtype)

            if skip_types and rdtype in skip_types:
                continue
            if limit_types and rdtype not in limit_types:
                continue

            records.add((fqdn, rdtype))

    return sorted(records)


def main(args: argparse.Namespace | None = None) -> None:
    if args is None:
        ap = argparse.ArgumentParser(
            prog="dnskit compare",
            description="Compare DNS records between old and new DNS servers",
        )
        ap.add_argument("--zone-file", required=True, help="Path to BIND zone file")
        ap.add_argument("--origin", required=True, help="Zone origin, e.g. example.com.")
        ap.add_argument(
            "--new-ip",
            default="205.251.195.175",
            help="New authoritative IP to query (default: 205.251.195.175)",
        )
        ap.add_argument(
            "--old-ns",
            default=None,
            help="Comma-separated resolvers for old DNS (default: system resolvers)",
        )
        ap.add_argument(
            "--types",
            default=None,
            help="Comma-separated list of types to include, e.g. A,MX,TXT",
        )
        ap.add_argument(
            "--skip-types",
            default="SOA",
            help="Comma-separated list of types to skip (default: SOA)",
        )
        args = ap.parse_args()
    console = Console()

    limit_types = (
        {t.strip().upper() for t in args.types.split(",")} if args.types else None
    )
    skip_types = (
        {t.strip().upper() for t in args.skip_types.split(",")}
        if args.skip_types
        else DEFAULT_SKIP_TYPES
    )

    old_ns = [ip.strip() for ip in args.old_ns.split(",")] if args.old_ns else None
    old_resolver = build_resolver(nameservers=old_ns)
    new_resolver = build_resolver(nameservers=[args.new_ip])

    records = parse_zone(args.zone_file, args.origin, limit_types, skip_types)

    rows = []
    for fqdn, rdtype in records:
        old_vals = fetch_rrset(fqdn, rdtype, old_resolver)
        new_vals = fetch_rrset(fqdn, rdtype, new_resolver)
        status = "MATCH" if old_vals == new_vals else "DIFF"
        rows.append((fqdn, rdtype, status, old_vals, new_vals))

    mismatches = [r for r in rows if r[2] == "DIFF"]
    console.print("\n[bold]=== DNS Comparison Report ===[/bold]")
    console.print(f"Zone file: [cyan]{args.zone_file}[/cyan]")
    console.print(f"Origin:    [cyan]{args.origin}[/cyan]")
    console.print(
        f"Old view:  [cyan]{'system resolvers' if not old_ns else old_ns}[/cyan]"
    )
    console.print(f"New view:  [cyan]@{args.new_ip}[/cyan]")
    console.print(f"Checked:   [green]{len(records)}[/green] record name/type pairs")
    console.print(f"Mismatches:[yellow]{len(mismatches)}[/yellow]\n")

    table = Table(title="DNS Record Diff", show_lines=True)

    table.add_column("Record", style="bold")
    table.add_column("Type", style="magenta")
    table.add_column("Status", justify="center")
    table.add_column("Old Values", overflow="fold")
    table.add_column("New Values", overflow="fold")

    for fqdn, rdtype, status, old_vals, new_vals in rows:
        status_text = Text(status)
        if status == "MATCH":
            status_text.stylize("bold green")
        else:
            status_text.stylize("bold red")

        old_str = "\n".join(old_vals) if old_vals else "[dim][missing][/dim]"
        new_str = "\n".join(new_vals) if new_vals else "[dim][missing][/dim]"

        table.add_row(fqdn, rdtype, status_text, old_str, new_str)

    console.print(table)

    if mismatches:
        console.print("\n[bold red]Differences only:[/bold red]")
        for fqdn, rdtype, status, old_vals, new_vals in mismatches:
            console.print(f"- [bold]{fqdn}[/bold] {rdtype}")
            console.print(f"  OLD: {old_vals if old_vals else '[missing]'}")
            console.print(f"  NEW: {new_vals if new_vals else '[missing]'}")
            console.print()
    else:
        console.print("\n[bold green]No differences found![/bold green]")


if __name__ == "__main__":
    main()
