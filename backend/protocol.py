"""M1 RPC primitives recovered from this build. See evidence/protocol-findings.md.

This module implements byte codecs, not world simulation or client compatibility.
"""
from datetime import datetime, timezone
import struct
import time

MAX_FRAME = 8 * 1024 * 1024
PLAIN = 0x8000
XOR = 0x7fff

TICKS_PER_DAY = 86400 * 10_000_000


def saved_utc_ticks(stamp, *, default=None):
    """Convert a SQLite UTC timestamp, including older timezone-less saves."""
    try:
        instant = datetime.fromisoformat(stamp)
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=timezone.utc)
        elapsed = instant - datetime(1, 1, 1, tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return default
    return (elapsed.days * 86400 + elapsed.seconds) * 10_000_000 + elapsed.microseconds * 10


def utc_ticks():
    """UTC time in 100-nanosecond ticks since 0001-01-01, as used on the wire."""
    return time.time_ns() // 100 + 621355968000000000


class ProtocolError(ValueError):
    pass

def signed(value, bits=32):
    if type(value) is not int or not -(1 << (bits-1)) <= value < (1 << (bits-1)):
        raise ProtocolError(f'value outside signed {bits}-bit range')
    return unsigned((value << 1) ^ (value >> (bits-1)),bits)

def unsigned(n,bits=64):
    if type(n) is not int or not 0<=n<1<<bits:
        raise ProtocolError(f'value outside unsigned {bits}-bit range')
    out=bytearray()
    while n>=128:
        out.append((n&127)|128);n>>=7
    out.append(n)
    return bytes(out)

def object_id(value,dictionary=None):
    """Dictionary-aware int64, inverse of native reader 0x1434248a0."""
    plain=signed(value,64)
    if dictionary is None:return plain
    if not 0<len(dictionary)<=32767:raise ProtocolError('invalid dictionary count')
    try:index=dictionary.index(value)+1
    except ValueError:
        if not -(1<<62)<=value<1<<62:
            raise ProtocolError('64-bit value needs a dictionary entry')
        return unsigned(((value<<1)^(value>>63))<<1)
    return unsigned((index<<1)|1)

def string(value):
    if not isinstance(value,str) or '\0' in value:
        raise ProtocolError('expected text without embedded NUL')
    if not value:return signed(0)
    if value.isascii():
        b=value.encode('ascii')+b'\0';return signed(len(b))+b
    b=value.encode('utf-16le')+b'\0\0'
    return signed(-(len(b)//2))+b

class Reader:
    def __init__(self,data,dictionary=None):
        self.data=memoryview(data);self.pos=0;self.dictionary=dictionary
    def take(self,n):
        if n<0 or self.pos+n>len(self.data):raise ProtocolError('truncated payload')
        b=bytes(self.data[self.pos:self.pos+n]);self.pos+=n;return b
    def unsigned(self,bits=64):
        n=0
        for i in range((bits+6)//7):
            b=self.take(1)[0];n|=(b&127)<<(7*i)
            if not b&128:
                if n >= 1<<bits:raise ProtocolError('integer overflow')
                return n
        raise ProtocolError('unterminated or oversized integer')
    def signed(self,bits=32):
        n=self.unsigned(bits)
        return (n>>1)^-(n&1)
    def object_id(self):
        if self.dictionary is None:return self.signed(64)
        raw=self.unsigned()
        if raw&1:
            index=raw>>1
            if not 1<=index<=min(len(self.dictionary),32767):
                raise ProtocolError('invalid dictionary index')
            return self.dictionary[index-1]
        return (raw>>2)^-((raw>>1)&1)
    def string(self):
        size=self.signed()
        if size==0:return ''
        if abs(size)>MAX_FRAME:raise ProtocolError('string exceeds limit')
        b=self.take(abs(size)*(2 if size<0 else 1))
        tail=b'\0\0' if size<0 else b'\0'
        if not b.endswith(tail):raise ProtocolError('string missing terminator')
        try:return b[:-len(tail)].decode('utf-16le' if size<0 else 'ascii')
        except UnicodeError as exc:raise ProtocolError('invalid string encoding') from exc
    def boolean(self):
        b=self.take(1)[0]
        if b>1:raise ProtocolError('invalid bool')
        return bool(b)
    def finish(self):
        if self.pos != len(self.data):raise ProtocolError(f'{len(self.data)-self.pos} trailing bytes')

def xor_payload(payload,key):
    if not key:raise ProtocolError('XOR frame requires a nonempty negotiated key')
    return bytes(b^key[i%len(key)] for i,b in enumerate(payload))

def frame(payload,key=None):
    if not 0<len(payload)<=MAX_FRAME:raise ProtocolError('invalid frame length')
    b=xor_payload(payload,key) if key is not None else payload
    return struct.pack('<iiH',len(b),-len(b),XOR if key is not None else PLAIN)+b

class Framer:
    def __init__(self,key=None):self.pending=bytearray();self.key=key
    def feed(self,data):
        return [payload for payload,_ in self.feed_packets(data)]
    def feed_packets(self,data):
        """Return payload/mode pairs so replies can preserve the peer's frame mode."""
        if len(self.pending)+len(data)>MAX_FRAME*2+20:raise ProtocolError('receive buffer limit')
        self.pending.extend(data);out=[]
        while len(self.pending)>=10:
            size,inverse,mode=struct.unpack_from('<iiH',self.pending)
            if not 0<size<=MAX_FRAME or size+inverse!=0:raise ProtocolError('invalid length header')
            if mode not in (PLAIN,XOR):raise ProtocolError('unknown frame mode')
            if len(self.pending)<size+10:break
            b=bytes(self.pending[10:10+size]);del self.pending[:10+size]
            out.append((xor_payload(b,self.key) if mode==XOR else b,mode))
        return out

def rpc(request_id,procedure_id,body=b'',dictionary=None):
    prefix=[signed(request_id,32)]
    if dictionary is not None:
        if not 0<len(dictionary)<=32767:raise ProtocolError('invalid dictionary count')
        if procedure_id==30003:raise ProtocolError('nested dictionary wrapper')
        prefix.extend([signed(30003,16),signed(len(dictionary))])
        previous=0
        for value in dictionary:
            signed(value,64)
            delta=(value-previous+(1<<63))%(1<<64)-(1<<63)
            prefix.append(signed(delta,64));previous=value
    return b''.join(prefix)+signed(procedure_id,16)+body

def read_rpc(payload):
    reader=Reader(payload)
    request_id=reader.signed(32);procedure_id=reader.signed(16)
    if procedure_id==30003:
        count=reader.signed()
        if not 0<=count<=32767:raise ProtocolError('invalid dictionary count')
        dictionary=[];value=0
        for _ in range(count):
            value=(value+reader.signed(64)+(1<<63))%(1<<64)-(1<<63)
            dictionary.append(value)
        reader.dictionary=tuple(dictionary) if dictionary else None
        procedure_id=reader.signed(16)
        if procedure_id==30003:raise ProtocolError('nested dictionary wrapper')
    return request_id,procedure_id,reader

def login_response(info,dictionary=None):
    """Field order from native receive dispatch at 0x14352e260, procedure 1."""
    return b''.join([
        signed(info['LoginResultType']),string(info['GameServerAddr']),
        signed(info['Port'],16),signed(info['GameServerIndex']),
        string(info['GameServerVersion']),string(info['SessionToken']),
        object_id(info['AccountUid'],dictionary),string(info['AccountName']),
        bytes([bool(info['ForcedCrossPlayOff'])]),object_id(info['QueueNumber'],dictionary),
    ])

def read_login_response(reader):
    result={
        'LoginResultType':reader.signed(), 'GameServerAddr':reader.string(),
        'Port':reader.signed(16),'GameServerIndex':reader.signed(),
        'GameServerVersion':reader.string(),'SessionToken':reader.string(),
        'AccountUid':reader.object_id(),'AccountName':reader.string(),
        'ForcedCrossPlayOff':reader.boolean(),'QueueNumber':reader.object_id(),
    }
    reader.finish();return result
