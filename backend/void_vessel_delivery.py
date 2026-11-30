"""Deliver only committed offers to the original local completion callback."""
import asyncio
from inventory_transactions import InventoryTransaction
from observed_rpc import world_context
from void_vessel_rewards import offer
from interaction_inventory import Reject
from session_state import read,write


class VesselDelivery:
    def __init__(self,service,script,launch_id,record):
        self.service=service;self.script=script;self.launch_id=launch_id;self.record=record;self.bound={}
        self.lock=asyncio.Lock()

    async def handle(self,event):
        async with self.lock:
            await self._handle(event)

    async def _handle(self,event):
        receipt=event['receipt'];uid=self.service.account_uid
        reply=dict(account_uid=str(uid),receipt=receipt,ok=False,retry=False)
        try:
            if event['account_uid']!=str(uid) or not receipt.startswith(self.launch_id+':vessel:'):raise ValueError('Vessel callback account/launch mismatch')
            context=world_context(self.service,uid,None)
            identity=(context['world_id'],context.get('run_id'))
            if not identity[1]:raise Reject(17,'Vessel run is not ready')
            if receipt in self.bound and self.bound[receipt]!=identity:raise ValueError('Stale vessel completion callback')
            self.bound[receipt]=identity
            feature='vessel-delivery:'+identity[1];tid=context['map_sub_data']['Id']
            with self.service.store.connection() as db:
                db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
                result,replayed=offer(tx,context,event['remain_seconds'])
                notices=tx.flush()+getattr(tx,'progress_notices',[])
                delivery=read(db,uid,feature,tid,None)
                if delivery is None:
                    # Persist the original encoded deltas in the award transaction.
                    # Replaying offer() does not mutate inventory or rebuild them.
                    delivery=dict(notices=[(p,b.hex()) for p,b in notices],delivered=False)
                    write(db,uid,feature,tid,delivery)
            if not delivery['delivered']:
                notices=[(p,bytes.fromhex(b)) for p,b in delivery['notices']]
                try:
                    sent=await self.service.push_game_notices(uid,notices)
                except OSError as exc:
                    raise Reject(17,'Vessel notice transport interrupted') from exc
                if not sent:raise Reject(17,'Vessel delivery is not ready')
            current=world_context(self.service,uid,None)
            if current is not context or (current['world_id'],current.get('run_id'))!=identity:
                raise ValueError('World changed during vessel delivery')
            if not delivery['delivered']:
                with self.service.store.connection() as db:
                    db.execute('BEGIN IMMEDIATE')
                    delivery['delivered']=True
                    write(db,uid,feature,tid,delivery)
            reply.update(ok=True,result=result)
            self.record(dict(event='vessel_offer_committed',reward_groups=[v['Id'] for v in result['Tids']],replayed=replayed))
        except Exception as exc:
            reply.update(reason=str(exc),retry=isinstance(exc,Reject) and exc.reason==17)
            self.record(dict(event='vessel_offer_waiting' if reply['retry'] else 'vessel_offer_failed',reason=str(exc)))
        self.script.post(dict(type='vessel-completion',payload=reply))
