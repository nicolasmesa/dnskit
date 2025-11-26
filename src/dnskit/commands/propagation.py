"""
DNS delegation / propagation checker.

Uses system + public resolvers to see which NS set they currently return.
Compares returned NS to your "expected old" and "expected new" sets.
Optionally, sanity-checks selected record types across resolvers.
"""

import argparse

import dns.exception
import dns.rdatatype
import dns.resolver
from rich.console import Console
from rich.table import Table
from rich.text import Text

DEFAULT_RESOLVERS = [
    ("Google", "8.8.8.8"),
    ("Google2", "8.8.4.4"),
    ("Cloudflare", "1.1.1.1"),
    ("Cloudflare2", "1.0.0.1"),
    ("Quad9", "9.9.9.9"),
    ("OpenDNS", "208.67.222.222"),
    ("OpenDNS2", "208.67.220.220"),
    ("CleanBrowsing", "185.228.168.9"),
]


def build_resolver(ns_ip: str, timeout: float = 2.5) -> dns.resolver.Resolver:
    r = dns.resolver.Resolver(configure=False)
    r.nameservers = [ns_ip]
    r.timeout = timeout
    r.lifetime = timeout
    return r


def normalize_name(n: str) -> str:
    n = n.strip()
    if not n.endswith("."):
        n += "."
    return n.lower()


def fetch_ns(domain: str, resolver: dns.resolver.Resolver) -> list[str]:
    try:
        ans = resolver.resolve(domain, "NS", raise_on_no_answer=False)
        if ans.rrset is None:
            return []
        return sorted(normalize_name(r.to_text()) for r in ans.rrset)
    except (
        dns.resolver.NXDOMAIN,
        dns.resolver.NoAnswer,
        dns.resolver.NoNameservers,
        dns.exception.Timeout,
    ):
        return []
    except Exception:
        return []


def fetch_rrset(
    domain: str, name: str, rdtype: str, resolver: dns.resolver.Resolver
) -> list[str]:
    fqdn = name
    if fqdn == "@":
        fqdn = domain
    elif not fqdn.endswith("."):
        fqdn = f"{fqdn}.{domain}"
    try:
        ans = resolver.resolve(fqdn, rdtype, raise_on_no_answer=False)
        if ans.rrset is None:
            return []
        return sorted(r.to_text() for r in ans.rrset)
    except (
        dns.resolver.NXDOMAIN,
        dns.resolver.NoAnswer,
        dns.resolver.NoNameservers,
        dns.exception.Timeout,
    ):
        return []
    except Exception:
        return []


def classify(ns_list: list[str], old_set: set[str], new_set: set[str]) -> str:
    s = set(ns_list)
    if not s:
        return "NOANSWER"
    if s == old_set:
        return "OLD"
    if s == new_set:
        return "NEW"
    if s.issubset(old_set):
        return "OLD(partial)"
    if s.issubset(new_set):
        return "NEW(partial)"
    return "MIXED"


def parse_check_records(spec: str | None) -> list[tuple[str, str]]:
    """
    Parse spec format: "@,A;@,MX;google._domainkey,TXT"
    Returns list of (name, type) tuples.
    """
    out = []
    if not spec:
        return out
    for chunk in spec.split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        name, rtype = [c.strip() for c in chunk.split(",", 1)]
        out.append((name, rtype.upper()))
    return out


def main(args: argparse.Namespace | None = None) -> None:
    if args is None:
        ap = argparse.ArgumentParser(
            prog="dnskit propagation",
            description="Check DNS delegation propagation across public resolvers",
        )
        ap.add_argument("--domain", required=True, help="Zone apex, e.g. example.com.")
        ap.add_argument(
            "--old-ns",
            required=True,
            help="Comma-separated OLD authoritative NS names",
        )
        ap.add_argument(
            "--new-ns",
            required=True,
            help="Comma-separated NEW authoritative NS names",
        )
        ap.add_argument(
            "--check-records",
            default=None,
            help='Optional spec: "@,A;@,MX;google._domainkey,TXT"',
        )
        ap.add_argument(
            "--extra-resolvers",
            default=None,
            help="Comma-separated extra recursive resolver IPs to sample",
        )
        args = ap.parse_args()
    console = Console()

    domain = normalize_name(args.domain)

    old_set = {normalize_name(x) for x in args.old_ns.split(",") if x.strip()}
    new_set = {normalize_name(x) for x in args.new_ns.split(",") if x.strip()}

    resolvers = list(DEFAULT_RESOLVERS)
    if args.extra_resolvers:
        for ip in args.extra_resolvers.split(","):
            ip = ip.strip()
            if ip:
                resolvers.append((f"Extra({ip})", ip))

    check_records = parse_check_records(args.check_records)

    table = Table(title=f"Delegation/Propagation for {domain}", show_lines=True)
    table.add_column("Resolver", style="bold")
    table.add_column("IP", style="cyan")
    table.add_column("NS Returned", overflow="fold")
    table.add_column("Class", justify="center")

    rows = []
    for label, ip in resolvers:
        r = build_resolver(ip)
        ns_vals = fetch_ns(domain, r)
        cls = classify(ns_vals, old_set, new_set)
        rows.append((label, ip, ns_vals, cls))

    order_key = {
        "NEW": 0,
        "NEW(partial)": 1,
        "MIXED": 2,
        "OLD(partial)": 3,
        "OLD": 4,
        "NOANSWER": 5,
    }
    rows.sort(key=lambda x: order_key.get(x[3], 99))

    for label, ip, ns_vals, cls in rows:
        cls_text = Text(cls)
        if cls.startswith("NEW"):
            cls_text.stylize("bold green")
        elif cls.startswith("OLD"):
            cls_text.stylize("bold yellow")
        elif cls == "MIXED":
            cls_text.stylize("bold red")
        else:
            cls_text.stylize("dim")

        ns_str = "\n".join(ns_vals) if ns_vals else "[dim][no answer][/dim]"
        table.add_row(label, ip, ns_str, cls_text)

    console.print(table)

    counts: dict[str, int] = {}
    for _, _, _, cls in rows:
        counts[cls] = counts.get(cls, 0) + 1
    console.print(
        "\n[bold]Summary:[/bold] " + ", ".join(f"{k}={v}" for k, v in counts.items())
    )

    if check_records:
        console.print("\n[bold]Record sanity checks (by resolver):[/bold]")
        rec_table = Table(show_lines=True)
        rec_table.add_column("Resolver")
        rec_table.add_column("Record")
        rec_table.add_column("Type")
        rec_table.add_column("Answer (first 3)", overflow="fold")

        for label, ip, _, _ in rows:
            r = build_resolver(ip)
            for name, rtype in check_records:
                vals = fetch_rrset(domain, name, rtype, r)
                shown = vals[:3]
                ans_str = "\n".join(shown) if shown else "[dim][missing][/dim]"
                if len(vals) > 3:
                    ans_str += f"\n[dim]... +{len(vals)-3} more[/dim]"
                rec_table.add_row(label, name, rtype, ans_str)

        console.print(rec_table)


if __name__ == "__main__":
    main()
