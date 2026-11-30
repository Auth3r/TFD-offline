"""Ordered guest-save RPC delivery over the room relay; no game process calls."""
import asyncio
import base64
import binascii
import hashlib

from multiplayer_relay import CHUNK, MAX_BODY
from multiplayer_state import Rejected
from protocol import ProtocolError, Reader, signed, unsigned, string
from world_progress import GameReply


def pack_reply(reply):
    if reply is None:return b'\0'
    if not isinstance(reply,bytes):raise ProtocolError('Game handler did not return a wire response')
    notices=getattr(reply,'notices',())
    if len(notices)>4096:raise ProtocolError('Too many game response notices')
    parts=[b'\1',bytes([bool(getattr(reply,'notices_before_reply',False))]),unsigned(len(reply),32),bytes(reply),unsigned(len(notices),32)]
    for proc,body in notices:
        if type(proc) is not int or not 1<=proc<=32767 or not isinstance(body,bytes):
            raise ProtocolError('Invalid game notice')
        parts.extend((signed(proc,16),unsigned(len(body),32),body))
    mission=getattr(reply,'mission_id',None);receipt=getattr(reply,'mission_receipt',None)
    if mission is None and receipt is None:parts.append(b'\0')
    else:
        if type(mission) is not int or not 1<=mission<2**31 or not isinstance(receipt,str) or not 1<=len(receipt)<=256:
            raise ProtocolError('Invalid mission receipt metadata')
        parts.extend((b'\1',signed(mission),string(receipt)))
    raw=b''.join(parts)
    if len(raw)>MAX_BODY:raise ProtocolError('Game response exceeds the relay limit')
    return raw


def unpack_reply(raw):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_BODY:raise ProtocolError('Invalid relay response body')
    reader=Reader(raw)
    if not reader.boolean():reader.finish();return None
    before=reader.boolean();body=reader.take(reader.unsigned(32));count=reader.unsigned(32)
    if count>4096:raise ProtocolError('Too many relay notices')
    notices=[]
    for _ in range(count):
        proc=reader.signed(16)
        if not 1<=proc<=32767:raise ProtocolError('Invalid relay notice procedure')
        notices.append((proc,reader.take(reader.unsigned(32))))
    reply=GameReply(body,notices);reply.notices_before_reply=before
    if reader.boolean():
        reply.mission_id=reader.signed();reply.mission_receipt=reader.string()
        if reply.mission_id<=0 or not 1<=len(reply.mission_receipt)<=256:raise ProtocolError('Invalid relay mission receipt')
    reader.finish();return reply


class GameRelayClient:
    def __init__(self, client, execute, *, failure=None, timeout=35):
        self.client,self.execute=client,execute
        self.failure=failure or (lambda:None)
        self.timeout=timeout
        self.sequence=0
        self.pending={}
        self.queue=asyncio.Queue(maxsize=16)
        self.worker=None
        self.seen={}
        self.closed=False

    def start(self):
        if self.worker is not None:raise RuntimeError('Game relay consumer already started')
        self.worker=asyncio.create_task(self._consume())

    def handle(self, event):
        """Called by the single hub event pump; never blocks chat or room close."""
        kind=event['type']
        if kind not in ('game.request','game.response','game.failed'):return False
        if self.closed:return True
        key=(event['room'],event['member'],event['call_sequence'])
        if kind=='game.request':
            if self.client.welcome is None or event['member']!=self.client.welcome['uid']:
                raise ProtocolError('Game relay event belongs to a different local account')
            if key[2]<=self.seen.get(key[0],0):raise ProtocolError('Game operation was delivered more than once')
            if len(self.seen)>16:raise ProtocolError('Old game rooms were not released')
            self.seen[key[0]]=key[2]
            try:self.queue.put_nowait(event)
            except asyncio.QueueFull as exc:raise ProtocolError('Guest game worker is backlogged') from exc
        else:
            future=self.pending.get(key)
            if future is not None and not future.done():
                if kind=='game.failed':future.set_exception(ConnectionError('Guest game request failed'))
                else:future.set_result(event)
        return True

    async def _upload(self, op, args, raw):
        for offset in range(0,len(raw),CHUNK):
            end=offset+min(CHUNK,len(raw)-offset)
            reply=await self.client.request(op,**args,offset=offset,data=base64.b64encode(raw[offset:end]).decode('ascii'))
            if reply.get('offset')!=end:raise ProtocolError('Relay upload offset changed')

    async def _download(self, args, direction, size, digest, inline=None):
        if type(size) is not int or not 0<=size<=MAX_BODY or not isinstance(digest,str):
            raise ProtocolError('Invalid relay download descriptor')
        raw=bytearray()
        if inline is not None:
            if not isinstance(inline, str) or len(inline)>CHUNK*2 or size>CHUNK:
                raise ProtocolError('Invalid inline relay descriptor')
            try: raw.extend(base64.b64decode(inline, validate=True))
            except (ValueError,binascii.Error) as exc: raise ProtocolError('Invalid inline relay encoding') from exc
            if len(raw)!=size: raise ProtocolError('Invalid inline relay length')
        while len(raw)<size:
            result=await self.client.request('game.read',**args,direction=direction,offset=len(raw))
            if (result.get('offset')!=len(raw) or result.get('size')!=size or result.get('digest')!=digest
                    or not isinstance(result.get('data'),str) or len(result['data'])>CHUNK*2):
                raise ProtocolError('Relay download changed identity or size')
            try:part=base64.b64decode(result['data'],validate=True)
            except (ValueError,binascii.Error) as exc:raise ProtocolError('Invalid relay response chunk') from exc
            if not part or len(part)>CHUNK or len(raw)+len(part)>size:raise ProtocolError('Invalid relay response length')
            raw.extend(part)
        if hashlib.sha256(raw).hexdigest()!=digest:raise ProtocolError('Relay response digest mismatch')
        return bytes(raw)

    async def call(self, room, member, procedure, body):
        if self.closed or len(self.pending)>=16 or not isinstance(body,bytes) or len(body)>MAX_BODY:
            raise ProtocolError('Game relay is unavailable or request is too large')
        self.sequence+=1
        args=dict(room_id=room,member=member,sequence=self.sequence)
        key=(room,member,self.sequence);future=asyncio.get_running_loop().create_future();self.pending[key]=future
        try:
            async with asyncio.timeout(self.timeout):
                descriptor=dict(procedure=procedure,size=len(body),digest=hashlib.sha256(body).hexdigest())
                if len(body)<=CHUNK:
                    start=await self.client.request('game.submit',**args,**descriptor,
                        data=base64.b64encode(body).decode('ascii'))
                    if start.get('phase')!='executing':raise ProtocolError('A new relay operation already exists')
                else:
                    start=await self.client.request('game.begin',**args,**descriptor)
                    if start.get('phase')!='uploading':raise ProtocolError('A new relay operation already exists')
                    await self._upload('game.chunk',args,body)
                    await self.client.request('game.publish',**args)
                descriptor=await future
                reply=unpack_reply(await self._download(args,'response',descriptor['size'],descriptor['digest'],descriptor.get('data')))
                await self.client.request('game.ack',**args)
                return reply
        finally:
            self.pending.pop(key,None)
            if not future.done():future.cancel()

    async def _consume(self):
        try:
            while True:
                event=await self.queue.get()
                args=dict(room_id=event['room'],member=event['member'],sequence=event['call_sequence'])
                try:
                    body=await self._download(args,'request',event['size'],event['digest'],event.get('data'))
                    # The save-side executor rechecks current membership, world
                    # and the exact body owner immediately before dispatch.
                    receipt='mp-rpc:'+event['room']+':'+str(event['call_sequence'])
                    result=await self.execute(event['room'],event['host'],event['procedure'],body,receipt)
                    raw=pack_reply(result)
                    descriptor=dict(size=len(raw),digest=hashlib.sha256(raw).hexdigest())
                    if len(raw)<=CHUNK:
                        await self.client.request('game.respond',**args,**descriptor,
                            data=base64.b64encode(raw).decode('ascii'))
                    else:
                        await self.client.request('game.reply_begin',**args,**descriptor)
                        await self._upload('game.reply_chunk',args,raw)
                        await self.client.request('game.reply_finish',**args)
                except asyncio.CancelledError:raise
                except Exception:
                    try:await self.client.request('game.fail',**args)
                    except (ConnectionError,Rejected,TimeoutError):pass
                finally:self.queue.task_done()
        except asyncio.CancelledError:raise
        except Exception:self.failure()

    def close_room(self, room):
        self.seen.pop(room,None)
        for key,future in list(self.pending.items()):
            if key[0]==room and not future.done():future.set_exception(ConnectionError('Game room closed'))

    async def close(self):
        self.closed=True
        for future in self.pending.values():
            if not future.done():future.set_exception(ConnectionError('Game relay closed'))
        if self.worker is not None:
            self.worker.cancel();await asyncio.gather(self.worker,return_exceptions=True)
            self.worker=None
