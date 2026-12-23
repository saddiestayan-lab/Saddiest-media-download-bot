import ipaddress, socket
from urllib.parse import urlparse

PRIVATE = [
    ipaddress.ip_network(x) for x in (
        "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
        "127.0.0.0/8", "169.254.0.0/16", "0.0.0.0/8"
    )
]

ALLOWED = [
    "youtube.com", "youtu.be", "instagram.com", "instagr.am",
    "tiktok.com", "twitter.com", "x.com", "facebook.com",
    "reddit.com", "vimeo.com", "soundcloud.com", "dailymotion.com"
]

def extract_url(text):
    for t in text.split():
        if t.startswith(("http://", "https://")):
            return t
    return None

def validate_url(url):
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        return False, "bad_scheme"
    host = (p.hostname or "").lower()
    if not any(host == d or host.endswith("." + d) for d in ALLOWED):
        return False, f"unsupported:{host}"
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False, "dns_fail"
    for i in infos:
        ip = i[4][0]
        try:
            addr = ipaddress.ip_address(ip)
            if any(addr in net for net in PRIVATE):
                return False, "private_ip"
        except ValueError:
            return False, "bad_ip"
    return True, "ok"
