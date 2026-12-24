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


class AvailabilityLost(ConnectionError):
    """Transient failure only in the read-only item check."""


def availability(pace,key,stage,ids):
    try:
        return pace.call(key,stage,ids=ids)
    except (TimeoutError,ConnectionError,http.client.IncompleteRead) as error:
        # No query, key, IDs or original exception text in status messages.
        if not getattr(pace,'restart_availability',False):
            raise
        raise AvailabilityLost() from None


def recollect(collect,notify,stop):
    """Retry once, including discovery and both reads. No partial data survive."""
    try:
        return collect(),0
    except AvailabilityLost:
        pass
    notify('逐件核验连接中断，丢弃本轮。等待 65 秒后检查安全连接。')
    if stop.wait(65) or stop.is_set():
        raise wx.Problem('STOPPED')
    probe(stop)
    if stop.is_set():
        raise wx.Problem('STOPPED')
    notify('安全连接通过，重新预搜并双读同一组。仅重采一次。')
    return collect(),1
