"""AgitExit is an account-scoped one-way release, not world travel.

Pinned native chain: ServerRequestAgitExit -> 1443eb890 -> interface +928
-> 144e5d6f0 -> 3415. It registers no response callback. Local single-player
rooms have no remote visitor reservation; native room exit handles the UI.
"""
from protocol import ProtocolError
from wire_schemas import parse

REQUEST=[('AccountUid','i64')]


def handle(service,account,body):
    request = parse(REQUEST, body)
    uid=account['AccountUid']
    if request['AccountUid']!=uid:raise ProtocolError('Agit exit account mismatch')
    # Release transient local visit bookkeeping if a room entry created it.
    # Do not tear down the authenticated world/socket or change its destination.
    visit=getattr(service,'agit_visits',{}).pop(uid,None)
    service.event('GameService','agit_exit_received',procedure=3415,released_visit=visit is not None)
    return None
