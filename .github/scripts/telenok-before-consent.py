"""Whom the app calls before the consent: packets of its user, by kind. No unknown address or name is printed."""
import collections, hashlib, ipaddress, re, sys
TELEGRAM = [ipaddress.ip_network(n) for n in """149.154.160.0/20 91.108.4.0/22 91.108.8.0/22 91.108.12.0/22
91.108.16.0/22 91.108.20.0/22 91.108.56.0/22 91.105.192.0/23 95.161.64.0/20 185.76.151.0/24
2001:b28:f23d::/48 2001:b28:f23f::/48 2001:67c:4e8::/48 2001:b28:f23c::/48 2a0a:f280::/32""".split()]
OPEN = {}
for owner, ones in {"Google": "8.8.8.8 8.8.4.4 2001:4860:4860::8888 2001:4860:4860::8844",
                    "Cloudflare": "1.1.1.1 1.0.0.1 2606:4700:4700::1111 2606:4700:4700::1001",
                    "Yandex": "77.88.8.8 77.88.8.1", "Quad9": "9.9.9.9 149.112.112.112",
                    "AdGuard": "94.140.14.14 94.140.15.15"}.items():
    for one in ones.split():
        OPEN[one] = owner
NAMES = ("telegram.org", "t.me", "telenok.me", "google.com", "google.ru", "googleapis.com", "cloudflare-dns.com",
         "dns.google", "yandex.net", "yandex.ru")


def mark(name):
    return hashlib.sha256(name.encode()).hexdigest()[:12]


names, seen, others, resolved = collections.Counter(), collections.Counter(), {}, {}
for line in open(sys.argv[1], errors="replace"):
    asked = re.search(r" (?:A|AAAA|HTTPS|SRV|TXT)\? (\S+?)\.? ", line)
    if asked:
        name = asked[1].lower()
        names[name if any(name == n or name.endswith("." + n) for n in NAMES) else
              "the source of the list 5" if mark(name) == "80cc716425b9" else "UNKNOWN name " + mark(name)] += 1
        continue
    hit = re.search(r"IP6? \S+ > (\S+)\.(\d+): (.)", line)
    if not hit:
        continue
    address, port, rest = ipaddress.ip_address(hit[1]), hit[2], hit[3]
    way = "tcp" if "Flags" in line else "udp"
    if any(address in net for net in TELEGRAM if net.version == address.version):
        kind = "Telegram"
    elif str(address) in OPEN:
        kind = "OPEN DNS of " + OPEN[str(address)]
    else:
        kind = "other %d" % others.setdefault(address, len(others) + 1)
    seen["%s, %s %s" % (kind, way, port)] += 1
print("names asked:")
for name, times in names.most_common():
    print("  %4d  %s" % (times, name))
print("packets out:")
for kind, times in seen.most_common():
    print("  %4d  %s" % (times, kind))
print("total: %d packets, %d of them to open DNS, %d other addresses" % (
    sum(seen.values()), sum(t for k, t in seen.items() if k.startswith("OPEN")), len(others)))
