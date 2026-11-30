"""Run the existing durable loot flow for one member of a shared world."""
import json
import re

from field_loot_delivery import FieldLootDelivery, DeliveryPending
from protocol import ProtocolError
from world_progress import GameReply

LOOT_REQUEST = 32701
MAX_EVENT = 64 * 1024
EVENTS = frozenset(('native_field_drop_requested','native_monster_drop_requested','native_field_pickup_requested'))


def encode_event(event):
    raw=json.dumps(event,separators=(',',':')).encode('utf8')
    if len(raw)>MAX_EVENT:raise ProtocolError('Native loot request exceeds bounds')
    return raw


def decode_event(raw, room, uid):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_EVENT:raise ProtocolError('Invalid native loot body')
    try:value=json.loads(raw)
    except (ValueError,UnicodeError) as exc:raise ProtocolError('Invalid native loot encoding') from exc
    if not isinstance(value,dict) or set(value)!={'event','receipt','request'} or value['event'] not in EVENTS:
        raise ProtocolError('Unknown native loot operation')
    request=value['request']
    if (not isinstance(request,dict) or request.get('account_uid')!=str(uid) or request.get('room')!=room
            or not isinstance(value['receipt'],str) or not 1<=len(value['receipt'])<=200
            or not isinstance(request.get('world'),str) or not re.fullmatch(r'[0-9]{1,10}:[0-9]{1,10}',request['world'])):
        raise ProtocolError('Native loot is not owned by this member world')
    return value


class _Service:
    def __init__(self, source):self.source=source;self.notices=[]
    def __getattr__(self,name):return getattr(self.source,name)
    async def push_game_notices(self, uid, notices):
        if uid!=self.source.account_uid:raise ProtocolError('Loot notification account changed')
        # The original 150 handler resolves AccountUId to its world controller
        # and forwards that member's client RPC. A second direct guest push can
        # apply the same delta twice. Return the one committed notice to the
        # host; RoomGameplay retains it until the host channel accepts it.
        self.notices.extend(notices)
        return True


class RoomLoot(FieldLootDelivery):
    def __init__(self, game):
        self.game=game;self.room=game.room['room'];self.context=game.context
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,70}',self.room):raise ProtocolError('Invalid room loot namespace')
        self.responses=[];proxy=_Service(game.service)
        super().__init__(game.service.store,proxy,'mp_'+self.room,self.responses.append,
            lambda event:game.service.log(dict(service='GameService',**event)))

    def current_context(self):
        if self.game.room is None or self.game.room['room']!=self.room or self.game.context is not self.context:
            raise DeliveryPending('Shared world is no longer current')
        return self.context

    async def execute(self, raw):
        event=decode_event(raw,self.room,self.loot.uid)
        # RoomGameplay serializes this with the member's ordinary inventory RPC.
        self.responses.clear();self.service.notices.clear()
        await self.handle(event)
        if len(self.responses)!=1:raise ProtocolError('Loot handler did not produce one response')
        value=self.responses.pop()['payload'];value['room']=self.room
        return GameReply(json.dumps(value,separators=(',',':')).encode('utf8'),list(self.service.notices))


def decode_reply(raw, event, uid):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=2*1024*1024:raise ProtocolError('Invalid native loot response')
    try:value=json.loads(raw)
    except (ValueError,UnicodeError) as exc:raise ProtocolError('Invalid loot response encoding') from exc
    action='pickup' if event['event']=='native_field_pickup_requested' else 'drop'
    if (not isinstance(value,dict) or value.get('account_uid')!=str(uid) or value.get('room')!=event['request']['room']
            or value.get('receipt')!=event['receipt'] or value.get('action')!=action or type(value.get('ok')) is not bool):
        raise ProtocolError('Loot response ownership or receipt mismatch')
    return value
