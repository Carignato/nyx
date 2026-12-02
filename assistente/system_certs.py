"""Verify HTTPS with the operating system's certificate store (truststore).

Behind corporate proxies that re-sign HTTPS, the company root certificate is trusted by
Windows but not by Python's bundled list. Verification stays on: Python simply accepts
what Windows accepts.

Import this module first in every entry point: libraries such as edge_tts build their SSL
context at import time. It is deliberately not a .pth hook, because patching ssl at
interpreter startup breaks pip on Windows (pip carries its own copy of truststore).
"""
try:
    import truststore
except ImportError:          # older installs: keep Python's own list
    pass
else:
    truststore.inject_into_ssl()
