"""Real grant -> 401 -> 450 -> SQLite cold-read for owned enhanced modules."""
from pathlib import Path
import os
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BACKEND=Path(os.environ.get('TFD_MODULE_BACKEND',ROOT/'backend')).resolve()
sys.path.insert(0,str(BACKEND))
from storage import Store
from initial_profile import ensure_owner
from inventory_transactions import InventoryTransaction,settle_items
from gameplay_catalog import quests
from login_server import LocalService
from protocol import ProtocolError,Reader
from rune_schemas import RUNE_LOADOUT
from support_schemas import SUPPORT_MUTATIONS
from wire_schemas import encode,parse


class MaxModuleSaveTests(unittest.TestCase):
    def setUp(self):
        parent=ROOT/'.repo-review/temp';parent.mkdir(parents=True,exist_ok=True)
        temporary=tempfile.TemporaryDirectory(prefix='max-module-',dir=parent)
        self.addCleanup(temporary.cleanup)
        self.path=Path(temporary.name)/'synthetic.sqlite3'
        self.store=Store(self.path);self.account=self.store.local_account('SyntheticModuleSave')
        self.uid=self.account['AccountUid'];self.player=101000001;self.module=251001004
        self.store.create_character(self.uid,self.player)
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('UPDATE characters SET level=40,max_level=40 WHERE account_uid=?',(self.uid,))
            db.execute('UPDATE account_mastery SET level=9 WHERE account_uid=?',(self.uid,))
            tx=InventoryTransaction(db,self.uid);owner=ensure_owner(tx,5,self.player)
            self.socket=next(r['SocketIndex'] for r in owner['RuneSockets'] if r['SubClassType']==0)
            tx.flush(notify=False)
        self.service=LocalService(self.store,log=lambda _:None)

    def grant(self,origin):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if origin=='quest':
                settle_items(db,self.uid,quests()[630500223])
            else:
                from gm_service import GMService
                tx=InventoryTransaction(db,self.uid)
                GMService(self.store,self.uid,lambda:True)._grant(tx,4,self.module,1,enhance=True)
                tx.flush(notify=False)
        group=next(r for r in self.store.load_collection(self.uid,'support_inventory')['Value']['Runes'] if r['Tid']==self.module)
        return next(r['Uid'] for r in group['Items'] if r['Enchant']==10)

    def save(self,module_uid,*,socket=None,account_uid=None):
        positions=[] if module_uid is None else [dict(RuneUid=module_uid,RuneSubClassType=0,
                                                     SocketIndex=self.socket if socket is None else socket)]
        request=dict(AccountUid=self.uid if account_uid is None else account_uid,
            OwnerTidBox=dict(Type=5,TemplateId=self.player),LoadoutSlotIndex=0,
            PositionBundle=dict(RunePositionList=positions))
        reply=self.service.game_request(self.account,401,Reader(encode(SUPPORT_MUTATIONS[401][0],request)))
        return parse(SUPPORT_MUTATIONS[401][1],reply)['Notification'],reply

    def cold_slot(self):
        cold=Store(self.path)
        bundle=cold.load_collection(self.uid,'rune_loadouts')['Value']
        owner=next(r for r in bundle['Values'] if r['OwnerTid']==dict(Type=5,TemplateId=self.player))
        return next(r for r in owner['LoadoutSlots'] if r['LoadoutSlotIndex']==0)

    def assert_saved(self,module_uid):
        reason,reply=self.save(module_uid)
        self.assertEqual(reason,1)
        self.assertTrue(reply.notices_before_reply)
        notice=next(payload for procedure,payload in reply.notices if procedure==450)
        owner=parse(RUNE_LOADOUT,notice)
        self.assertEqual(owner['OwnerTid'],dict(Type=5,TemplateId=self.player))
        slot=next(r for r in owner['LoadoutSlots'] if r['LoadoutSlotIndex']==0)
        self.assertIn(module_uid,[r['RuneUid'] for r in slot['RuneEquips']])
        self.assertEqual([module_uid],[r['RuneUid'] for r in self.cold_slot()['RuneEquips']])
        inv=self.store.load_collection(self.uid,'support_inventory')['Value']
        item=next(r for g in inv['Runes'] for r in g['Items'] if r['Uid']==module_uid)
        self.assertEqual(item['Enchant'],10)
        self.assertEqual(self.store.load_mastery(self.uid)['Level'],9)

    def test_actual_quest_granted_max_module_saves_at_rank9(self):
        self.assert_saved(self.grant('quest'))

    def test_actual_gm_grant_helper_max_module_saves_at_rank9(self):
        self.assert_saved(self.grant('gm'))

    def test_repeat_save_and_remove_publish_complete_cache_state(self):
        module=self.grant('gm');self.assert_saved(module)
        before=self.cold_slot();self.assert_saved(module)
        self.assertEqual(self.cold_slot(),before)
        reason,reply=self.save(None);self.assertEqual(reason,1)
        notice=parse(RUNE_LOADOUT,next(body for proc,body in reply.notices if proc==450))
        slot=next(r for r in notice['LoadoutSlots'] if r['LoadoutSlotIndex']==0)
        self.assertTrue(slot['RuneEquips'])
        self.assertTrue(all(r['RuneUid']==0 for r in slot['RuneEquips']))
        self.assertEqual(self.cold_slot()['RuneEquips'],[])

    def test_wrong_account_and_unowned_module_do_not_save(self):
        module=self.grant('gm');before=self.cold_slot()
        with self.assertRaises(ProtocolError):self.save(module,account_uid=self.uid+1)
        reason,reply=self.save(module+99999);self.assertEqual(reason,5)
        self.assertFalse(reply.notices);self.assertEqual(self.cold_slot(),before)

    def test_invalid_socket_and_real_capacity_rule_remain(self):
        module=self.grant('gm');before=self.cold_slot()
        self.assertEqual(self.save(module,socket=255)[0],13)
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,self.uid)
            owner=next(r for r in tx.read('rune_loadouts')['Values'] if r['OwnerTid']==dict(Type=5,TemplateId=self.player))
            owner['MaxCapacityBase']=1;tx.flush(notify=False)
        reason,reply=self.save(module);self.assertEqual(reason,10)
        self.assertFalse(reply.notices);self.assertEqual(self.cold_slot(),before)

    def test_ancestor_keeps_its_individual_mastery_gate(self):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,self.uid)
            tx.grant(4,261001001,1)
            inv=tx.read('support_inventory')
            module=next(g['Items'][0]['Uid'] for g in inv['Runes'] if g['Tid']==261001001)
            meta=next(r for r in inv['AncestorRuneInfos'] if r['RuneUid']==module)
            meta['RequiredMasteryLevel']=10;tx.flush(notify=False)
        before=self.cold_slot();reason,reply=self.save(module)
        self.assertEqual(reason,57);self.assertFalse(reply.notices)
        self.assertEqual(self.cold_slot(),before)
        with self.store.connection() as db:
            db.execute('UPDATE account_mastery SET level=10 WHERE account_uid=?',(self.uid,))
        self.assertEqual(self.save(module)[0],1)
        self.assertEqual([module],[r['RuneUid'] for r in self.cold_slot()['RuneEquips']])


if __name__=='__main__':unittest.main()
