"""A single credential-free TLS check at the collector's fixed host."""
import http.client
import ssl
import time
import collector as wx


def probe(stop):
    if (wx.root/'OFFLINE_ONLY').is_file():
        raise wx.Problem('OFFLINE_FIXTURE')
    if stop.is_set():
        raise wx.Problem('STOPPED')
    conn=http.client.HTTPSConnection('api.waxpeer.com',timeout=12,context=ssl.create_default_context())
    try:
        start=time.monotonic()
        conn.connect()
        if stop.is_set():
            raise wx.Problem('STOPPED')
        return round((time.monotonic()-start)*1000)
    finally:
        conn.close()
