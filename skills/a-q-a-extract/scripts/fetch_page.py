"""Bounded, direct public HTTPS reads for a local command-line client."""
import http.client
import ipaddress
import re
import socket
import ssl
import time
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

MAX_BYTES = 2_000_000
REDIRECTS = {301, 302, 303, 307, 308}
SPECIAL = tuple(map(ipaddress.ip_network, (
    "192.0.0.0/24", "192.88.99.0/24", "168.63.129.16/32",
)))


def target(url):
    if len(url) > 2048 or re.search(r"[\x00-\x20\x7f\\]", url):
        raise ValueError("Invalid URL")
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.username is not None
            or parts.port not in (None, 443) or not parts.hostname):
        raise ValueError("Use a public HTTPS URL without credentials, port 443 only")
    host = parts.hostname.encode("idna").decode("ascii").lower()
    labels = host.split(".")
    if (len(host) > 253 or len(labels) < 2
            or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", labels[-1])
            or labels[-1] in {"localhost", "internal", "home", "local", "arpa", "onion", "test"}
            or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s)
                       for s in labels)):
        raise ValueError("Use a public domain name")
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = quote(parts.query, safe="/%:@!$&'()*+,;=-._~?")
    return host, urlunsplit(("https", host, path, query, ""))


def resolve(host):
    addresses = socket.getaddrinfo(host + ".", 443, socket.AF_INET, socket.SOCK_STREAM)
    if not addresses:
        raise ValueError("No IPv4 address")
    for item in addresses:
        ip = ipaddress.IPv4Address(item[4][0])
        if not ip.is_global or ip.is_multicast or any(ip in net for net in SPECIAL):
            raise ValueError("Non-public network destination blocked")
    return addresses[0][4]


class DirectHTTPS(http.client.HTTPConnection):
    """Connect to the validated IP, preserving the hostname for TLS and HTTP."""
    default_port = 443

    def connect(self):
        address = resolve(self.host)
        context = ssl.create_default_context()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(self.timeout)
            sock.connect(address)
            self.sock = context.wrap_socket(sock, server_hostname=self.host)


def decode(raw, charset=None):
    match = re.search(rb"""charset\s*=\s*["']?([\w.-]+)""", raw[:2048], re.I)
    label = (charset or (match[1].decode("ascii") if match else "")).lower()
    encoding = {
        "shift_jis": "cp932", "shift-jis": "cp932", "windows-31j": "cp932",
        "sjis": "cp932", "cp932": "cp932", "euc-jp": "euc_jp",
        "iso-2022-jp": "iso2022_jp", "iso-8859-1": "cp1252", "windows-1252": "cp1252",
    }.get(label, "utf-8-sig")
    return raw.decode(encoding, errors="replace")


def fetch(url):
    deadline = time.monotonic() + 15
    for hop in range(4):
        host, url = target(url)
        parts = urlsplit(url)
        path = parts.path + ("?" + parts.query if parts.query else "")
        conn = DirectHTTPS(host, timeout=6)
        try:
            conn.request("GET", path, headers={
                "User-Agent": "a-q-a-Extract/1.0 (+https://github.com/a-q-a/a-q-a-skills)",
                "Accept": "text/html,application/xhtml+xml,text/plain",
            })
            with conn.getresponse() as response:
                if response.status in REDIRECTS and response.getheader("Location"):
                    url = urljoin(url, response.getheader("Location"))
                    continue
                if response.status != 200:
                    raise ValueError(f"HTTP {response.status}")
                content_type = response.headers.get_content_type()
                if content_type not in ("text/html", "application/xhtml+xml", "text/plain"):
                    raise ValueError("Expected HTML or plain text")
                if response.getheader("Content-Encoding", "identity").lower() != "identity":
                    raise ValueError("Compressed HTTP response not supported")
                data = bytearray()
                while block := response.read1(65536):
                    data.extend(block)
                    if len(data) > MAX_BYTES:
                        raise ValueError("Page exceeds 2 MB")
                    if time.monotonic() > deadline:
                        raise TimeoutError("Page took too long to download")
                text = decode(bytes(data), response.headers.get_content_charset())
                return url, text, content_type == "text/plain"
        finally:
            conn.close()
    raise ValueError("Too many redirects")
