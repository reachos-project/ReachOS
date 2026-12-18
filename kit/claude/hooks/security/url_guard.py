#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""url_guard.py -- PreToolUse (WebFetch, Bash, and browser-navigation tools): check every URL a
tool is about to reach.

WHY: an assistant that fetches what a page, a file or an e-mail told it to fetch is the classic
exfiltration and phishing path -- and a typo-squatted mirror resolves in DNS like the real one.
In one deployment the coordinator came close to recommending a hostile look-alike of a well-known
site, on the strength of DNS alone; the user stopped it.

ORDER OF EVALUATION (lists in `security.url_lists`, an example file of common industry practice):
  0. a cloud instance-metadata endpoint, in any spelling the guard can parse     -> DENY, always
     (169.254.0.0/16 -- the link-local range where AWS, Azure, GCP, Oracle and DigitalOcean
     serve metadata, AWS ECS's 169.254.170.2 included -- fd00:ec2::254, metadata.google.internal,
     metadata.goog, instance-data(.ec2.internal), Alibaba's 100.100.100.200, Oracle's legacy
     192.0.0.192; decimal, hex and IPv4-mapped IPv6 forms of those addresses). Such an endpoint
     hands out the machine's cloud credentials to whoever asks from inside it. In a Bash
     command these names are refused even without a scheme (`curl 169.254.169.254/...`).
  1. unparseable URL, or a URL carrying credentials (`user:pass@host`)          -> DENY
  2. host on the DENY list (exact or any sub-domain): paste and file-drop sites,
     request catchers, tunnels, URL shorteners, known look-alikes              -> DENY
  3. host on the ALLOW list                                                     -> allow, fast path
  4. offline signals, each recorded: an IDN (punycode `xn--`) label, a raw public
     IP literal, a TLD on the suspicious list, more than `max_labels` labels.
     A hard signal (punycode, raw public IP) DENIES; the others are recorded.
The allow list is a SHORTCUT, not the gate: an empty allow list denies nothing by itself.

This guard deliberately makes no network call. Signals that need the network (DNS, reverse
lookup, certificate name, historical snapshots) belong to the human check before a URL is
RECOMMENDED to the user -- the place no hook reaches. It therefore cannot see a name that
RESOLVES to a metadata address (a DNS record you do not control pointing at 169.254.169.254):
blocking that is the OS sandbox's or the network's job.

What reaches the log is the URL without its user-info, query string and fragment.
"""
import ipaddress
import json
import os
import re
import sys
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "url-guard"
URL_RX = re.compile(r"\b(?:https?|ftp)://[^\s'\"<>`)\]]+", re.I)
METADATA_NAMES = {"metadata.google.internal", "metadata.goog", "metadata", "instance-data",
                  "instance-data.ec2.internal"}
METADATA_NETS = [ipaddress.ip_network(n) for n in ("169.254.0.0/16", "fd00:ec2::254/128", "100.100.100.200/32",
                                                   "192.0.0.192/32")]
METADATA_IN_TEXT = re.compile(r"(?i)(?<![\w.])(?:169\.254\.\d{1,3}\.\d{1,3}|fd00:ec2::254|100\.100\.100\.200|"
                              r"192\.0\.0\.192|metadata\.google\.internal|metadata\.goog|"
                              r"instance-data(?:\.ec2\.internal)?)(?![\w-])")


def parse_ip(host):
    """The address behind a host string, including the spellings a URL parser leaves alone:
    a plain decimal (2852039166), hex (0xa9fea9fe), dotted octal/hex parts, bracketed IPv6."""
    h = host.strip("[]")
    try:
        ip = ipaddress.ip_address(h)
        return ip.ipv4_mapped or ip if ip.version == 6 else ip
    except ValueError:
        pass
    try:
        parts = h.split(".")
        if 1 <= len(parts) <= 4 and all(re.fullmatch(r"0x[0-9a-f]+|0[0-7]*|[1-9][0-9]*", p, re.I) for p in parts):
            nums = [int(p, 16) if p.lower().startswith("0x") else int(p, 8) if p.startswith("0") and len(p) > 1 else int(p)
                    for p in parts]
            if len(nums) == 1:
                return ipaddress.ip_address(nums[0])
            val = 0
            for n in nums[:-1]:
                val = (val << 8) | (n & 0xFF)
            val = (val << (8 * (5 - len(nums)))) | nums[-1]
            return ipaddress.ip_address(val & 0xFFFFFFFF)
    except ValueError:
        pass
    return None


def is_metadata(host):
    if host in METADATA_NAMES:
        return True
    ip = parse_ip(host)
    return ip is not None and any(ip in n for n in METADATA_NETS if n.version == ip.version)


def lists(cfg, sec):
    path = _guard.expand(cfg, sec.get("url_lists") or "")
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        d = {}
    return ({h.lower() for h in d.get("deny") or []}, {h.lower() for h in d.get("allow") or []},
            {t.lower().lstrip(".") for t in d.get("suspicious_tlds") or []}, int(d.get("max_labels") or 6))


def on(host, names):
    parts = host.split(".")
    return any(".".join(parts[i:]) in names for i in range(len(parts)))


def urls_of(data):
    ti = data.get("tool_input") or {}
    found = []
    for k in ("url", "uri", "href"):
        if isinstance(ti.get(k), str):
            found.append(ti[k])
    if isinstance(ti.get("command"), str):
        found += URL_RX.findall(ti["command"])
    return found


def verdict(url, deny, allow, tlds, max_labels):
    try:
        u = urlsplit(url.strip())
        host = (u.hostname or "").lower().rstrip(".")
    except ValueError:
        return "deny", "unparseable URL"
    if not host:
        return "deny", "no host"
    if is_metadata(host):
        return "deny", "cloud instance-metadata endpoint (it hands out the machine's credentials)"
    if u.username or u.password:
        return "deny", "credentials embedded in the URL"
    if on(host, deny):
        return "deny", "host on the deny list"
    if on(host, allow):
        return "allow", "allow list"
    try:
        ip = ipaddress.ip_address(host)
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            return "deny", "raw public IP address instead of a name"
        return "allow", "private address"
    except ValueError:
        pass
    if any(label.startswith("xn--") for label in host.split(".")):
        return "deny", "internationalised (punycode) label -- a common look-alike technique"
    notes = []
    if host.rsplit(".", 1)[-1] in tlds:
        notes.append("suspicious TLD")
    if host.count(".") + 1 > max_labels:
        notes.append("many labels")
    return "allow", ", ".join(notes) or "no signal"


def main(cfg, sec, data):
    ti = data.get("tool_input") or {}
    if isinstance(ti.get("command"), str):
        m = METADATA_IN_TEXT.search(ti["command"])
        if m:
            return _guard.deny(cfg, NAME, "cloud instance-metadata endpoint (%s) in the command: it hands out the machine's "
                               "credentials. If the user needs it, they run it themselves." % m.group(0),
                               "metadata endpoint in a command: %s" % m.group(0))
    found = urls_of(data)
    if not found:
        return 0
    deny, allow, tlds, max_labels = lists(cfg, sec)
    for url in found:
        v, why = verdict(url, deny, allow, tlds, max_labels)
        shown = _guard.redact_url(url)[:200]
        if v == "deny":
            return _guard.deny(cfg, NAME, "%s: %s. If the user asked for this exact URL, they can open it themselves."
                               % (why, shown[:120]), shown)
        if why not in ("allow list", "no signal", "private address"):
            _guard.record(cfg, NAME, "signal", "%s: %s" % (why, shown))
    return 0


if __name__ == "__main__":
    _guard.run(main)
