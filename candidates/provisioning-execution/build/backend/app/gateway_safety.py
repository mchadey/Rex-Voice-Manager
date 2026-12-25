"""Only display plain host[:port] proxy addresses; never echo opaque SIP parameters."""
import re
import ipaddress

def safe_proxy(value):
    if not value:
        return None
    if not isinstance(value,str) or len(value)>253:
        return "[redacted]"
    if value != value.strip():
        return "[redacted]"
    m=re.fullmatch(r"(?:sip:|sips:)?(\[[0-9a-fA-F:]+\]|[a-zA-Z0-9.-]+)(?::([0-9]{1,5}))?",value)
    if not m:
        return "[redacted]"
    host,port=m.groups()
    if port and not 1<=int(port)<=65535:
        return "[redacted]"
    if host.startswith("["):
        try: ipaddress.IPv6Address(host[1:-1])
        except ValueError: return "[redacted]"
    elif not all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?",p) for p in host.rstrip(".").split(".")):
        return "[redacted]"
    return value
