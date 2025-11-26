# dnskit

A DNS toolkit for zone comparison and propagation checking. Useful when migrating DNS between providers or verifying zone configurations.

## Installation

```bash
# Install with uv
uv tool install dnskit

# Or add to a project
uv add dnskit

# Or install with pip
pip install dnskit
```

## Commands

### `dnskit propagation`

Check DNS delegation propagation across multiple public resolvers. This is useful when you've changed nameservers and want to monitor how the change is propagating across the internet.

```bash
dnskit propagation --domain <DOMAIN> --old-ns <OLD_NS> --new-ns <NEW_NS> [OPTIONS]
```

**Required arguments:**

| Argument | Description |
|----------|-------------|
| `--domain` | Zone apex to check (e.g., `example.com.`) |
| `--old-ns` | Comma-separated list of old authoritative nameserver hostnames |
| `--new-ns` | Comma-separated list of new authoritative nameserver hostnames |

**Optional arguments:**

| Argument | Description |
|----------|-------------|
| `--check-records` | Additional records to verify across resolvers (format: `"name,TYPE;name,TYPE"`) |
| `--extra-resolvers` | Comma-separated list of additional resolver IPs to query |

**Example:**

```bash
# Check propagation after migrating from GoDaddy to AWS Route53
dnskit propagation \
    --domain example.com. \
    --old-ns ns11.domaincontrol.com.,ns12.domaincontrol.com. \
    --new-ns ns-1242.awsdns-27.org.,ns-1870.awsdns-41.co.uk.,ns-238.awsdns-29.com.,ns-943.awsdns-53.net.

# Also verify specific records are consistent
dnskit propagation \
    --domain example.com. \
    --old-ns ns1.old.com.,ns2.old.com. \
    --new-ns ns1.new.com.,ns2.new.com. \
    --check-records "@,A;@,MX;www,CNAME;google._domainkey,TXT"

# Add extra resolvers to the check
dnskit propagation \
    --domain example.com. \
    --old-ns ns1.old.com.,ns2.old.com. \
    --new-ns ns1.new.com.,ns2.new.com. \
    --extra-resolvers "9.9.9.9,208.67.222.222"
```

**Output:**

The command displays a table showing:
- Each resolver queried (Google, Cloudflare, Quad9, OpenDNS, etc.)
- The NS records returned by each resolver
- Classification: `NEW`, `OLD`, `MIXED`, or `NOANSWER`

Results are sorted with `NEW` at the top so you can quickly see propagation progress.

**Default resolvers checked:**

- Google DNS (8.8.8.8, 8.8.4.4)
- Cloudflare DNS (1.1.1.1, 1.0.0.1)
- Quad9 (9.9.9.9)
- OpenDNS (208.67.222.222, 208.67.220.220)
- CleanBrowsing (185.228.168.9)

---

### `dnskit compare`

Compare DNS records between two DNS servers by parsing a BIND zone file and querying both servers for each record. This is useful for verifying that a new DNS server has all the correct records before switching.

```bash
dnskit compare --zone-file <FILE> --origin <ORIGIN> [OPTIONS]
```

**Required arguments:**

| Argument | Description |
|----------|-------------|
| `--zone-file` | Path to a BIND-format zone file |
| `--origin` | Zone origin/apex (e.g., `example.com.`) |

**Optional arguments:**

| Argument | Default | Description |
|----------|---------|-------------|
| `--new-ip` | `205.251.195.175` | IP address of the new authoritative DNS server to query |
| `--old-ns` | System resolvers | Comma-separated resolver IPs for querying old DNS |
| `--types` | All types | Comma-separated list of record types to check (e.g., `A,MX,TXT`) |
| `--skip-types` | `SOA` | Comma-separated list of record types to skip |

**Example:**

```bash
# Compare zone file against a new Route53 nameserver
dnskit compare \
    --zone-file ./example.com.zone \
    --origin example.com. \
    --new-ip 205.251.195.175

# Use specific resolvers for the "old" DNS
dnskit compare \
    --zone-file ./example.com.zone \
    --origin example.com. \
    --new-ip 205.251.195.175 \
    --old-ns 8.8.8.8,1.1.1.1

# Only check specific record types
dnskit compare \
    --zone-file ./example.com.zone \
    --origin example.com. \
    --new-ip 205.251.195.175 \
    --types A,AAAA,CNAME,MX,TXT
```

**Output:**

The command displays:
- A summary showing the zone file, origin, and resolver configuration
- Total records checked and number of mismatches
- A detailed table with each record, its type, status (MATCH/DIFF), and values from both servers
- A compact list of differences (if any)

**Zone file format:**

The zone file should be in standard BIND format:

```
$ORIGIN example.com.
$TTL 300

@       IN  A       93.184.216.34
@       IN  MX  10  mail.example.com.
www     IN  CNAME   example.com.
mail    IN  A       93.184.216.35
```

---

## Use Cases

### DNS Migration Workflow

When migrating DNS from one provider to another:

1. **Export your zone** from the old provider (or create a zone file manually)

2. **Import to new provider** and note the new nameserver IPs

3. **Verify records match** before changing nameservers:
   ```bash
   dnskit compare \
       --zone-file ./myzone.txt \
       --origin mydomain.com. \
       --new-ip <NEW_NS_IP>
   ```

4. **Update nameservers** at your registrar

5. **Monitor propagation** until all resolvers see the new nameservers:
   ```bash
   dnskit propagation \
       --domain mydomain.com. \
       --old-ns ns1.oldprovider.com.,ns2.oldprovider.com. \
       --new-ns ns1.newprovider.com.,ns2.newprovider.com.
   ```

### Verifying DNS Changes

After making DNS changes, verify they're visible across the internet:

```bash
dnskit propagation \
    --domain example.com. \
    --old-ns ns1.example.com.,ns2.example.com. \
    --new-ns ns1.example.com.,ns2.example.com. \
    --check-records "@,A;www,A;@,MX"
```

---

## Development

```bash
# Clone the repository
git clone https://github.com/yourusername/dnskit.git
cd dnskit

# Install dependencies
uv sync

# Run the CLI
uv run dnskit --help

# Run tests
uv run pytest

# Lint code
uv run ruff check src/
```

## License

MIT
