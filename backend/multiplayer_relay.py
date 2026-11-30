"""Bounded room-owned game RPC mailboxes carried by the existing TLS hub.

The hub never executes save mutations. Only the assigned guest can reply to its
own request, and only its assigned host can fetch that reply. Sequence floors
survive acknowledgement so an old request cannot be re-published.
"""
from dataclasses import dataclass, field
import base64
import binascii
import hashlib
import re

from multiplayer_state import Rejected

CHUNK = 24 * 1024
MAX_BODY = 2 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
TIMEOUT = 45


@dataclass
class Transfer:
    size: int
    digest: str
    data: bytearray = field(default_factory=bytearray)

    def chunk(self, offset, data):
        if type(offset) is not int or offset != len(self.data) or not isinstance(data,str) or len(data)>CHUNK*2:
            raise Rejected('invalid_chunk', 'Relay chunk offset or encoding is invalid')
        try:
            part=base64.b64decode(data, validate=True)
        except (ValueError,binascii.Error) as exc:
            raise Rejected('invalid_chunk','Relay chunk is not base64') from exc
        if not part or len(part)>CHUNK or offset+len(part)>self.size:
            raise Rejected('invalid_chunk','Relay chunk is outside its declared body')
        self.data.extend(part)

    def finish(self):
        if len(self.data)!=self.size or hashlib.sha256(self.data).hexdigest()!=self.digest:
            raise Rejected('invalid_digest','Relay transfer is incomplete or corrupt')

    def read(self, offset):
        if type(offset) is not int or not 0<=offset<self.size:
            raise Rejected('invalid_offset','Relay read offset is invalid')
        return dict(offset=offset,size=self.size,digest=self.digest,
                    data=base64.b64encode(self.data[offset:offset+CHUNK]).decode('ascii'))


@dataclass
class Call:
    host: int
    procedure: int
    request: Transfer
    expires: float
    phase: str = 'uploading'
    response: Transfer | None = None


class RoomRelay:
    def __init__(self, hub):
        self.hub=hub
        self.calls={}
        self.highwater={}

    def prune(self):
        now=self.hub.clock()
        for key,call in list(self.calls.items()):
            room=self.hub.rooms.get(key[0])
            if room is None or key[1] not in room.members or call.host!=room.host:
                self.calls.pop(key,None)
            elif call.expires<=now:
                self.calls.pop(key,None)
                self.hub._event([call.host], 'game.failed', room=key[0], member=key[1], call_sequence=key[2], reason='relay_timeout')
        for key in list(self.highwater):
            if key[0] not in self.hub.rooms:self.highwater.pop(key)

    def _room(self, uid, room_id):
        self.prune()
        room=self.hub.rooms.get(room_id)
        player=self.hub.players.get(uid)
        if room is None or player is None or player.room!=room_id or uid not in room.members:
            raise Rejected('not_member','Relay requires this active room membership')
        if room.phase not in ('joining','running'):
            raise Rejected('wrong_phase','Relay requires a published native room')
        return room

    def _call(self, uid, room_id, member, sequence, *, host):
        room=self._room(uid,room_id)
        if type(member) is not int or type(sequence) is not int:
            raise Rejected('invalid_request','Relay identity and sequence must be integers')
        if (host and uid!=room.host) or (not host and uid!=member):
            raise Rejected('not_owner','Relay direction is not owned by this account')
        call=self.calls.get((room_id,member,sequence))
        if call is None or call.host!=room.host or member not in room.members or member==room.host:
            raise Rejected('unknown_call','Relay call is no longer allocated')
        return call

    def _transfer(self, size, digest, *, empty=False):
        if type(size) is not int or not (0 if empty else 1)<=size<=MAX_BODY:
            raise Rejected('invalid_body','Relay body size is invalid')
        if not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):
            raise Rejected('invalid_digest','Relay body digest is invalid')
        total=sum(c.request.size+(c.response.size if c.response else 0) for c in self.calls.values())
        if total+size>MAX_TOTAL:raise Rejected('relay_capacity','Relay transfer capacity is exhausted')
        return Transfer(size,digest)

    def begin(self, uid, room_id, member, sequence, procedure, size, digest):
        room=self._room(uid,room_id)
        if uid!=room.host:raise Rejected('not_host','Only the assigned native host may forward a game request')
        if type(member) is not int or member==uid or member not in room.members:
            raise Rejected('invalid_member','Relay target is not a guest in this room')
        if type(sequence) is not int or not 1<=sequence<2**53 or type(procedure) is not int or not 1<=procedure<=32767:
            raise Rejected('invalid_request','Invalid relay sequence or procedure')
        key=(room_id,member,sequence)
        previous=self.calls.get(key)
        if previous is not None:
            if (previous.procedure,previous.request.size,previous.request.digest)!=(procedure,size,digest):
                raise Rejected('replay_mismatch','The request sequence was already used for different data')
            return dict(phase=previous.phase)
        if sequence<=self.highwater.get((room_id,member),0):
            raise Rejected('stale_sequence','An acknowledged request cannot be published again')
        if len(self.calls)>=64 or sum(k[0]==room_id for k in self.calls)>=16:
            raise Rejected('relay_capacity','Too many outstanding game requests')
        request=self._transfer(size,digest,empty=True)
        self.calls[key]=Call(uid,procedure,request,self.hub.clock()+TIMEOUT)
        self.highwater[room_id,member]=sequence
        return dict(phase='uploading')

    def _inline(self, size, digest, data, *, empty=False):
        if type(size) is not int or size > CHUNK:
            raise Rejected('invalid_body', 'Inline body exceeds one relay frame')
        value = self._transfer(size, digest, empty=empty)
        if size == 0 and data == '':
            value.finish()
        else:
            value.chunk(0, data)
            value.finish()
        return value

    def submit(self, uid, room_id, member, sequence, procedure, size, digest, data):
        # Validate the complete frame before reserving a sequence or publishing
        # an event. This is the same owner, replay and budget boundary as chunks.
        value = self._inline(size, digest, data, empty=True)
        self.begin(uid, room_id, member, sequence, procedure, size, digest)
        call = self._call(uid, room_id, member, sequence, host=True)
        if call.phase == 'uploading':
            if call.request.data and call.request.data != value.data:
                raise Rejected('replay_mismatch', 'An inline request cannot overwrite a partial upload')
            call.request.data = value.data
        return self.publish(uid, room_id, member, sequence)

    def respond(self, uid, room_id, member, sequence, size, digest, data):
        call = self._call(uid, room_id, member, sequence, host=False)
        value = self._inline(size, digest, data)
        if call.phase == 'complete':
            if call.response.size != size or call.response.digest != digest:
                raise Rejected('replay_mismatch', 'A completed response cannot be changed')
            return {}
        if call.phase != 'executing':
            raise Rejected('wrong_phase', 'Guest response is already being delivered')
        call.response = value
        call.phase = 'replying'
        return self.reply_finish(uid, room_id, member, sequence)

    @staticmethod
    def inline_data(transfer):
        return dict(data=base64.b64encode(transfer.data).decode('ascii')) if transfer.size <= CHUNK else {}

    def chunk(self, uid, room_id, member, sequence, offset, data):
        call=self._call(uid,room_id,member,sequence,host=True)
        if call.phase!='uploading':raise Rejected('wrong_phase','Request is already published')
        call.request.chunk(offset,data)
        return dict(offset=len(call.request.data))

    def publish(self, uid, room_id, member, sequence):
        call=self._call(uid,room_id,member,sequence,host=True)
        if call.phase!='uploading':return dict(phase=call.phase)
        call.request.finish();call.phase='executing'
        self.hub._event([member],'game.request',room=room_id,host=uid,member=member,
            call_sequence=sequence,procedure=call.procedure,size=call.request.size,digest=call.request.digest,
            **self.inline_data(call.request))
        self._call(uid,room_id,member,sequence,host=True)
        return dict(phase=call.phase)

    def read(self, uid, room_id, member, sequence, direction, offset=0):
        if direction not in ('request','response'):raise Rejected('invalid_request','Unknown relay transfer direction')
        call=self._call(uid,room_id,member,sequence,host=direction=='response')
        if direction=='request':
            if call.phase=='uploading':raise Rejected('not_ready','Request upload has not completed')
            return call.request.read(offset)
        if call.phase!='complete':raise Rejected('not_ready','Guest response is not committed')
        return call.response.read(offset)

    def reply_begin(self, uid, room_id, member, sequence, size, digest):
        call=self._call(uid,room_id,member,sequence,host=False)
        if call.phase!='executing':raise Rejected('wrong_phase','Guest response is already being delivered')
        call.response=self._transfer(size,digest);call.phase='replying'
        return dict(offset=0)

    def reply_chunk(self, uid, room_id, member, sequence, offset, data):
        call=self._call(uid,room_id,member,sequence,host=False)
        if call.phase!='replying':raise Rejected('wrong_phase','Guest response has no active upload')
        call.response.chunk(offset,data)
        return dict(offset=len(call.response.data))

    def reply_finish(self, uid, room_id, member, sequence):
        call=self._call(uid,room_id,member,sequence,host=False)
        if call.phase=='complete':return {}
        if call.phase!='replying':raise Rejected('wrong_phase','Guest response has no active upload')
        call.response.finish();call.phase='complete'
        self.hub._event([call.host],'game.response',room=room_id,member=member,call_sequence=sequence,
            size=call.response.size,digest=call.response.digest, **self.inline_data(call.response))
        return {}

    def fail(self, uid, room_id, member, sequence):
        call=self._call(uid,room_id,member,sequence,host=False)
        if call.phase not in ('executing','replying'):raise Rejected('wrong_phase','Guest request has already completed')
        call.phase='failed';call.response=None
        self.hub._event([call.host],'game.failed',room=room_id,member=member,call_sequence=sequence,reason='guest_request_failed')
        return {}

    def state_changed(self, uid, room_id):
        room=self._room(uid,room_id)
        if uid!=room.host:
            self.hub._event([room.host],'game.state_changed',room=room_id,member=uid)
        return {}

    def ack(self, uid, room_id, member, sequence):
        call=self._call(uid,room_id,member,sequence,host=True)
        if call.phase not in ('complete','failed'):raise Rejected('wrong_phase','Cannot forget an uncompleted game operation')
        self.calls.pop((room_id,member,sequence))
        return {}
