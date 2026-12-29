"""One anonymous public CS2 subscription. No trading, credentials or replay.
https://docs.waxpeer.com/socketio and https://docs.waxpeer.com/trading-bot
"""
import json
import logging
from pathlib import Path
import time


URL = 'wss://waxpeer.com/socket.io/?EIO=4&transport=websocket'
SUBSCRIBE = '42["sub",{"name":"csgo"}]'
OFFLINE = Path(__file__).resolve().with_name('OFFLINE_ONLY')
_EVENTS = ('new', 'update', 'removed')
_LOG = logging.Logger('pycson316-public')
_LOG.disabled = True


class StreamError(Exception):
    """Only fixed codes from this module can cross the listener boundary."""


def _item(kind, data, names):
    """Select individual fields. Never forward raw messages or inspect links."""
    if (not isinstance(data, dict) or data.get('game') != 'csgo'
            or data.get('event', kind) != kind):
        raise ValueError
    name, ident = data.get('name'), data.get('item_id')
    if not isinstance(name, str) or not name or len(name) > 512:
        raise ValueError
    if type(ident) is int:
        ident = str(ident)
    if (not isinstance(ident, str) or not 1 <= len(ident) <= 20
            or not ident.isascii() or not ident.isdigit() or int(ident) == 0):
        raise ValueError
    price = data.get('price')
    if price is not None or kind != 'removed':
        if type(price) is not int or not 0 < price < 2**63:
            raise ValueError
    wear = data.get('float')
    if wear is not None and (type(wear) not in (int, float) or not 0 <= wear <= 1):
        raise ValueError
    if name not in names:
        return None
    delivery = data.get('delivery')
    if data.get('unlock_at') or data.get('send_until'):
        delivery = 'hold'
    if delivery not in ('regular', 'instant', 'hold', 'manual'):
        delivery = 'unknown'
    row = dict(kind=kind, id=ident, name=name, mills=price,
               wear=None if wear is None else float(wear),
               delivery=delivery, ts=time.time())
    paint = data.get('paint_index')
    if type(paint) is int and 0 <= paint < 2**31:
        row['paint'] = paint
    return row


def _serve(ws, stop, emit, names):
    """Default namespace, text events and server-initiated EIO4 pings."""
    state = 'opening'
    deadline = time.monotonic() + 12
    seen = invalid = 0

    def report():
        emit(dict(kind='traffic', ts=time.time(), seen=seen, invalid=invalid))

    try:
        while not stop.is_set():
            now = time.monotonic()
            if now >= deadline:
                raise StreamError('HEARTBEAT' if state == 'live' else 'HANDSHAKE')
            if state == 'live':
                if now >= next_report:
                    report()
                    seen = invalid = 0
                    next_report = now + 5
                # Pings continuing after a failed subscription aren't market data.
                if now - last_data >= 60:
                    raise StreamError('NO_TRAFFIC')
            try:
                packet = ws.recv(timeout=.5)
            except TimeoutError:
                continue
            if stop.is_set():
                return
            if not isinstance(packet, str) or not packet:
                raise StreamError('PROTOCOL')
            if packet == '1' or packet.startswith(('41', '44')):
                raise StreamError('DISCONNECTED')
            if state == 'opening':
                if not packet.startswith('0{'):
                    raise StreamError('HANDSHAKE')
                hello = json.loads(packet[1:])
                a, b = hello.get('pingInterval'), hello.get('pingTimeout')
                if not all(type(v) is int and 0 < v <= 300_000 for v in (a, b)):
                    raise StreamError('HANDSHAKE')
                heartbeat = (a+b)/1000
                ws.send('40')
                state = 'connecting'
            elif packet == '2':
                ws.send('3')
                if state == 'live':
                    deadline = time.monotonic() + heartbeat
            elif state == 'connecting':
                if packet != '40' and not packet.startswith('40{'):
                    raise StreamError('HANDSHAKE')
                if packet != '40' and not json.loads(packet[2:]).get('sid'):
                    raise StreamError('HANDSHAKE')
                ws.send(SUBSCRIBE)
                state = 'live'
                last_data = time.monotonic()
                deadline, next_report = last_data + heartbeat, last_data + 5
                # Subscription sent. Traffic is the independent liveness signal.
                emit(dict(kind='subscribed', ts=time.time()))
            elif packet.startswith('42'):
                try:
                    args = json.loads(packet[2:])
                    if not isinstance(args, list) or not args:
                        raise ValueError
                    if args[0] not in _EVENTS:
                        continue
                    if len(args) != 2:
                        raise ValueError
                    row = _item(args[0], args[1], names)
                except (ValueError, RecursionError):
                    invalid += 1
                    continue
                seen += 1
                last_data = time.monotonic()
                if row is not None:
                    emit(row)
    finally:
        if seen or invalid:
            report()


def listen(stop, emit, names):
    """Caller owns reconnect/backoff. A stopped listener never reconnects."""
    if stop.is_set():
        return
    if OFFLINE.exists():
        raise StreamError('OFFLINE_FIXTURE')
    try:
        from websockets.sync.client import connect
    except ImportError:
        raise StreamError('MISSING_WEBSOCKETS') from None
    try:
        with connect(URL, proxy=None, open_timeout=8, close_timeout=1,
                     ping_interval=None, max_size=1 << 20, max_queue=128,
                     logger=_LOG) as ws:
            _serve(ws, stop, emit, names)
    except StreamError:
        if not stop.is_set():
            raise
    except Exception:
        if not stop.is_set():
            raise StreamError('STREAM_CONNECT') from None
