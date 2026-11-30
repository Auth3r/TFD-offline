"""One owned 1110 reservation per room, with the existing catalog's entry gates."""
from __future__ import annotations
from copy import deepcopy
import ipaddress
import secrets
import threading
import time
from protocol import ProtocolError
from wire_schemas import JOIN_DEDICATED_RESULT, PRIVATE_WORLD_RESPONSE, defaults, encode, parse


class LocalWorldTravel:
    def __init__(self, service, *, clock=time.monotonic):
        self.service, self.clock = service, clock
        self.lock = threading.RLock()
        self.room = None
        self.pending = None
        self.key = None
        self.members = 0
        self.attributes = None

    def configure(self, room, key, members, attributes=None):
        if (not isinstance(room, str) or not room or len(room) > 128
                or not isinstance(key, list) or len(key) != 5
                or any(type(v) is not int or not 0 <= v <= 2147483647 for v in key)
                or type(members) is not int or not 2 <= members <= 4):
            raise ProtocolError('Invalid native travel allocation')
        with self.lock:
            if self.room is not None:
                raise ProtocolError('Previous native travel is still allocated')
            self.room, self.key, self.members = room, list(key), members
            self.attributes = deepcopy(attributes)

    def prepare(self, room, key, identity, *, endpoint=None):
        from instance_catalog import lookup, validate
        from instance_matching import attributes
        from matching_schemas import request_schema
        from multiplayer_native import profile_expectation
        from multiplayer_profiles import export_profile
        uid = self.service.account_uid
        with self.lock:
            if (self.room != room or self.key != key or self.pending is not None
                    or identity != dict(local_uid=str(uid), network_uid=str(uid))):
                raise ProtocolError('Native reservation ownership mismatch')
            members, requested_attrs = self.members, deepcopy(self.attributes)
        sub = dict(Id=key[2], Type=key[1], FieldDifficulty=key[3], BattleZoneId=0)
        entry = lookup(sub, key[0])
        request = defaults(request_schema(1310))
        if requested_attrs is not None:
            request['Req_4'] = requested_attrs
        request['Req_4']['InstancedDungeonPresetTid']['Id'] = key[4]
        with self.service.store.connection() as db:
            validate(db, uid, entry, False, members)
            account = db.execute('SELECT name FROM accounts WHERE uid=?', (uid,)).fetchone()
            attrs = attributes(request, entry, uid, db)
        if attrs['InstancedDungeonPresetTid']['Id'] != key[4]:
            raise ProtocolError('Room key does not contain the resolved difficulty preset')
        allocation = defaults(JOIN_DEDICATED_RESULT)
        allocation['Reason'] = 1
        info = allocation['SelectedDedicatedServerInfo']
        token = 'mp-world:' + secrets.token_urlsafe(32)
        info.update(IpAddr='', Port=7777, MapName=entry['map']['Level']['AssetPath']['AssetName'],
            MapTemplateId=key[0], MapSubData=sub, Private=False, Standalone=True, MwIndex=1,
            Oid=dict(Value=uid, ExtraInfo=token))
        if endpoint is not None:
            if not isinstance(endpoint, dict) or set(endpoint) != {'address', 'port'}:
                raise ProtocolError('Native guest endpoint is invalid')
            address = ipaddress.ip_address(endpoint['address'])
            port = endpoint['port']
            if address.is_unspecified or address.is_multicast or type(port) is not int or not 1024 <= port <= 65535:
                raise ProtocolError('Native guest endpoint is unusable')
            info.update(IpAddr=str(address), Port=port, Standalone=False)
        encode(JOIN_DEDICATED_RESULT, allocation)
        body = export_profile(self.service.store, uid, uid, account['name'], key[0])
        expected = profile_expectation(parse(PRIVATE_WORLD_RESPONSE, body))
        with self.lock:
            if self.room != room or self.key != key or self.pending is not None:
                raise ProtocolError('Native room was cancelled during reservation')
            if uid in self.service.instance_assignments:
                raise ProtocolError('An earlier instance reservation is still active')
            self.pending = dict(allocation=allocation, entry=entry, attributes=attrs,
                ticket=token, transferring=False, room=room, expires=self.clock()+90)
        return expected

    def claim(self, account, request):
        with self.lock:
            if self.room is None:
                return None
            rejected = defaults(JOIN_DEDICATED_RESULT)
            rejected['Reason'] = 2
            pending = self.pending
            if pending is None:return rejected
            info = pending['allocation']['SelectedDedicatedServerInfo']
            if (pending['transferring'] and account['AccountUid']==self.service.account_uid
                    and (request['MapTemplateId']!=info['MapTemplateId']
                         or request['MapSubData']!=info['MapSubData']
                         or request['PrivateField'] is True)):
                # An entered room must not intercept an ordinary return or
                # private destination. Only an accepted new reservation clears
                # gameplay ownership; rejection leaves the old room intact.
                return None
            if self.clock() >= pending['expires']:return rejected
            if (account['AccountUid'] != self.service.account_uid
                    or request['MapTemplateId'] != info['MapTemplateId']
                    or request['MapSubData'] != info['MapSubData']
                    or request['PrivateField'] is not False or request['Modifiers']):
                rejected['Reason'] = 4
                return rejected
            if pending['transferring']:
                rejected['Reason'] = 10
                return rejected
            pending['transferring'] = True
            # The normal 1400 handler consumes this only for the listen host.
            # The guest has no standalone 1400 and must not leave a local
            # reservation that would hijack its later return-to-city request.
            if info['Standalone']:
                self.service.instance_assignments[self.service.account_uid] = pending
            return deepcopy(pending['allocation'])

    def clear(self, room):
        with self.lock:
            if self.room != room:
                return
            assignment = self.service.instance_assignments.get(self.service.account_uid)
            if assignment is not None and assignment.get('room') == room:
                self.service.instance_assignments.pop(self.service.account_uid, None)
            self.pending = self.room = self.key = self.attributes = None
            self.members = 0
