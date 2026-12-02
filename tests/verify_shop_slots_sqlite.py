"""Actual purchase handler/wire/SQLite with new disposable accounts only.

The current backend already expands direct product slots before characters.
This check records that fact and the authorized saturated-gift policy; it does
not claim to reproduce the native UI gate.
"""
import argparse,ast,copy,hashlib,json,sqlite3,sys,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
CASE=HERE.parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--backend',type=Path,default=CASE/'backend')
ap.add_argument('--assets',type=Path,default=CASE/'backend')
ap.add_argument('--out',type=Path,default=HERE/'shop-slots-sqlite.json')
ap.add_argument('--pre-gift-policy',action='store_true',help='Expected red: execute the preserved pre-fix purchase handler')
ARGS=ap.parse_args();sys.path.insert(0,str(ARGS.backend))
import runtime_content as rc
from content_database import ContentDatabase
DATABASE=ARGS.assets/'evidence/client-update-20261117/content-catalog.sqlite3'
provider=ContentDatabase(DATABASE,assets=ARGS.assets)
rc.local_database=lambda ignored:provider
from runtime_content import by_id
from storage import Store
from inventory_transactions import InventoryTransaction
from session_inventory import slot_record
import session_rpc as rpc
from protocol import ProtocolError
from session_rpc_schemas import request_schema,response_schema
from wire_schemas import defaults,encode,parse
if ARGS.pre_gift_policy:
 baseline={'__name__':'pre_gift_slot_policy'}
 exec(compile((HERE/'pre-gift-slot-session_inventory.py').read_text('utf8'),'preserved-pre-gift-policy','exec'),baseline)
 rpc.purchases=baseline['purchases']

class Slots(unittest.TestCase):
 results=[]
 def setUp(self):
  fixtures=HERE/'shop-fixtures';fixtures.mkdir(exist_ok=True)
  self.tmp=tempfile.TemporaryDirectory(dir=fixtures);self.addCleanup(self.tmp.cleanup)
  self.path=Path(self.tmp.name)/'synthetic.sqlite3';self.store=Store(self.path)
  self.account=self.store.local_account('SlotsQA');self.uid=self.account['AccountUid']
  self.store.create_default_player_set(self.uid,106100002)
  self.service=types.SimpleNamespace(store=self.store,event=lambda *a,**k:None)
  # Use the actual base capacity and real native character IDs, including
  # the normal starter, with the purchased character deliberately unowned.
  from interaction_inventory import singleton
  rules=singleton('M1BalanceData');self.base=rules['BaseCharacterSlot']
  self.hard=self.base+rules['CharacterIncrementSlotByCash']
  players=[t for t in by_id('M1PlayerData') if t not in (101000002,101000010,101000027,101000037)]
  for t in players[:self.base-1]:self.store.create_character(self.uid,t)
  with self.store.connection() as db:
   tx=InventoryTransaction(db,self.uid);slot_record(tx,3);tx.currency(5,50000);tx.flush(notify=False)
  self.start=self.snapshot()
 def snapshot(self):
  with self.store.connection() as db:return '\n'.join(db.iterdump())
 def state(self):
  with Store(self.path).connection() as db:
   return dict(characters=[r[0] for r in db.execute('SELECT template_id FROM characters WHERE account_uid=? ORDER BY template_id',(self.uid,))],
    balance=db.execute('SELECT amount FROM account_currencies WHERE account_uid=? AND currency_type=5',(self.uid,)).fetchone()[0],
    slots=slot_record(InventoryTransaction(db,self.uid),3)['MaxCount'])
 def request(self,tid=103958017,count=1):
  req=defaults(request_schema(602));req['AccountUid']=self.uid
  item=dict(ProductTid=dict(Id=tid),ShopTemplateId=dict(Id=next(s for s,v in by_id('M1CommonShopData').items() if any(p['TemplateId']==tid for p in v['Items']))),
   Count=count,AdditionalData=dict(TicketDataId=dict(Id=0),ShopCouponUidBox=dict(Type=0,Uid=0),SelectorData=[],NxLogClientProductShopCategory=''))
  req['Bundle']['DataList']=[item];return req
 def call(self,req):
  self.reply=rpc.handle(self.service,self.account,602,encode(request_schema(602),req))
  return parse(response_schema(602),self.reply)['Notification']['BuyInfoList']
 def capacity(self,count):
  with self.store.connection() as db:
   tx=InventoryTransaction(db,self.uid);slot_record(tx,3)['MaxCount']=count;tx.flush(notify=False)
 def fill(self,count):
  with self.store.connection() as db:owned={r[0] for r in db.execute('SELECT template_id FROM characters WHERE account_uid=?',(self.uid,))}
  ids=[t for t in by_id('M1PlayerData') if t not in owned and t not in (101000010,101000027,101000037)]
  # The reviewed catalog has 37 character templates. Distinct future-template
  # sentinel rows exercise the SQL capacity count at 60 without claiming that
  # this catalog supplies 60 playable characters or projecting them natively.
  ids.extend(range(1900000000,1900000060))
  for t in ids[:count-len(owned)]:self.store.create_character(self.uid,t)
  self.assertEqual(count,len(self.state()['characters']))
 def rejected(self,request,reason):
  before=self.snapshot();result=self.call(request)
  self.assertTrue(all(r['Result']==reason for r in result),result)
  self.assertEqual(before,self.snapshot());return result
 def test_real_full_bundle_persists_slot_character_debit_once(self):
  before=self.state();self.assertEqual(self.base,len(before['characters']));self.assertEqual(self.base,before['slots'])
  result=self.call(self.request());after=self.state()
  self.assertEqual(1,result[0]['Result']);self.assertEqual(before['balance']-1690,after['balance'])
  self.assertEqual(before['slots']+1,after['slots']);self.assertEqual(len(before['characters'])+1,len(after['characters']))
  self.assertIn(101000010,after['characters']);self.assertEqual(1,sum(n==155 for n,_ in self.reply.notices))
  self.assertTrue(self.reply.notices_before_reply)
  committed=self.snapshot();self.assertNotEqual(1,self.call(self.request())[0]['Result']);self.assertEqual(committed,self.snapshot())
  self.results.append(dict(case='real_full_bundle_and_replay',before=before,after=after,product=103958017,slot_item=264015007))
 def test_plain_character_without_slot_remains_blocked(self):
  self.rejected(self.request(103950037),4)
 def test_insufficient_currency_cannot_expand_before_payment(self):
  with self.store.connection() as db:db.execute('UPDATE account_currencies SET amount=0 WHERE account_uid=? AND currency_type=5',(self.uid,))
  self.rejected(self.request(),5)
 def test_atcap_with_free_character_position_skips_slot_but_grants_rest(self):
  self.capacity(self.hard);before=self.state();result=self.call(self.request());after=self.state()
  self.assertEqual(1,result[0]['Result']);self.assertEqual(self.hard,after['slots'])
  self.assertEqual(len(before['characters'])+1,len(after['characters']));self.assertEqual(before['balance']-1690,after['balance'])
  self.assertFalse(any(n==155 for n,_ in self.reply.notices))
  self.assertFalse(any(r['ItemTid']['TemplateId']==264015007 for r in result[0]['AcquireList']))
 def test_sixty_owned_characters_rejects_new_character_atomically(self):
  self.capacity(self.hard);self.fill(self.hard);self.rejected(self.request(),4)
 def test_pure_character_slot_product_still_rejects_at_cap(self):
  self.capacity(self.hard)
  p=next(p for p in by_id('M1ProductData').values() if len(p['Items'])==1 and
   p['Items'][0]['Item']['Type']==3 and p['Items'][0]['Item'].get('Reference') and p['Items'][0]['Item']['Reference']['TemplateId']==264015007)
  self.rejected(self.request(p['TemplateId']),17)
 def test_sixty_owned_with_noncharacter_gift_bundle_succeeds_and_replay_is_atomic(self):
  self.capacity(self.hard);self.fill(self.hard);before=self.state();req=self.request(103958015)
  result=self.call(req);after=self.state();self.assertEqual(1,result[0]['Result'])
  self.assertEqual(self.hard,len(after['characters']));self.assertEqual(self.hard,after['slots'])
  self.assertLess(after['balance'],before['balance']);self.assertFalse(any(n==155 for n,_ in self.reply.notices))
  self.assertTrue(any(r['Tid']==107200003 for r in Store(self.path).load_collection(self.uid,'support_inventory')['Value']['FellowInfos']))
  self.assertFalse(any(r['ItemTid']['TemplateId']==264015007 for r in result[0]['AcquireList']))
  saved=self.snapshot();self.assertNotEqual(1,self.call(req)[0]['Result']);self.assertEqual(saved,self.snapshot())
  self.results.append(dict(case='60_actual_owned_noncharacter_bundle',product=103958015,before=before,after=after,unused_slot_not_in_receipt=True))
 def test_partial_gift_fills_only_remaining_capacity(self):
  # Synthetic quantity boundary of a real mixed product: three one-slot gifts,
  # two positions left. The paid item service, wire and SQL remain real.
  self.capacity(self.hard-2);products=copy.deepcopy(by_id('M1ProductData'))
  part=next(v for v in products[103958015]['Items'] if v['Item'].get('Reference') and v['Item']['Reference']['TemplateId']==264015007)
  part['Amount']=3;before=self.state()
  with patch('session_inventory.by_id',side_effect=lambda n:products if n=='M1ProductData' else by_id(n)):
   result=self.call(self.request(103958015))
  self.assertEqual(1,result[0]['Result']);self.assertEqual(self.hard,self.state()['slots'])
  self.assertLess(self.state()['balance'],before['balance']);self.assertEqual(1,sum(n==155 for n,_ in self.reply.notices))
  from session_rpc_schemas import schema
  notice=next(parse(schema('M1InventorySlotCount'),b) for n,b in self.reply.notices if n==155)
  self.assertEqual(self.hard,notice['MaxCount']);self.assertEqual(3,notice['InventoryType'])
  self.assertEqual(2,next(r['Count'] for r in result[0]['AcquireList'] if r['ItemTid']['TemplateId']==264015007))
  self.results.append(dict(case='synthetic_partial_gift_quantity',requested_slots=3,actual_increment=2,max_count=self.hard))
 def test_partial_multi_slot_item_does_not_report_an_unfulfilled_item(self):
  self.capacity(self.hard-2);products=copy.deepcopy(by_id('M1ProductData'))
  part=next(v for v in products[103958015]['Items'] if v['Item'].get('Reference') and v['Item']['Reference']['TemplateId']==264015007)
  part['Item']['Reference']['TemplateId']=264015012
  with patch('session_inventory.by_id',side_effect=lambda n:products if n=='M1ProductData' else by_id(n)):
   result=self.call(self.request(103958015))
  self.assertEqual(1,result[0]['Result']);self.assertEqual(self.hard,self.state()['slots'])
  self.assertFalse(any(r['ItemTid']['TemplateId']==264015012 for r in result[0]['AcquireList']))
  self.assertEqual(1,sum(n==155 for n,_ in self.reply.notices))
 def test_battlepass_extra_does_not_increase_the_gift_growth_limit(self):
  self.capacity(self.hard)
  with self.store.connection() as db:
   tx=InventoryTransaction(db,self.uid);slot_record(tx,3)['ExpandCountByBattlePass']=2;tx.flush(notify=False)
  self.assertEqual(1,self.call(self.request(103958015))[0]['Result']);self.assertEqual(self.hard,self.state()['slots'])
  self.assertFalse(any(n==155 for n,_ in self.reply.notices))
 def test_existing_battlepass_capacity_above_paid_cap_is_preserved(self):
  self.capacity(self.hard+2)
  with self.store.connection() as db:
   tx=InventoryTransaction(db,self.uid);slot_record(tx,3)['ExpandCountByBattlePass']=2;tx.flush(notify=False)
  self.assertEqual(1,self.call(self.request(103958015))[0]['Result']);self.assertEqual(self.hard+2,self.state()['slots'])
  self.assertFalse(any(n==155 for n,_ in self.reply.notices))
 def test_all_permanent_parts_owned_only_saturated_slot_left_is_rejected(self):
  tid=103958005;p=by_id('M1ProductData')[tid]
  for v in p['Items']:
   kind,t=v['Item']['Type'],v['Item']['Reference']['TemplateId']
   if kind==5:
    with self.store.connection() as db:owned=db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(self.uid,t)).fetchone()
    if not owned:self.store.create_character(self.uid,t)
   elif kind==7:
    with self.store.connection() as db:
     tx=InventoryTransaction(db,self.uid);tx.grant(7,t,v['Amount']);tx.flush(notify=False)
  self.capacity(self.hard);self.fill(self.hard)
  stamp=int(p['StartTime'])+1
  with patch('session_inventory.ticks',return_value=stamp):self.rejected(self.request(tid),17)
 def test_owned_gate_catalog_is_exact_mixed_character_slot_metadata(self):
  from session_inventory import shop_visibility_config
  cfg=shop_visibility_config();self.assertEqual(60,cfg['character_slot_limit'])
  rows=cfg['character_slot_bundles'];known=next(r for r in rows if r[:2]==[103020960,103958017])
  self.assertEqual([[101000010],1,4],known[2:])
  self.assertTrue(all(r[2] and r[3]>0 and r[4]>0 and [r[0],r[1]] in [p[:2] for p in cfg['pairs']] for r in rows))
  self.assertFalse(any(r[1]==103958015 for r in rows),'Non-character bundle needs no character-capacity hook')
  self.results.append(dict(case='native_gate_metadata',rows=len(rows),distinct_products=len({r[1] for r in rows}),limit=cfg['character_slot_limit']))
 def test_later_request_failure_rolls_back_expansion_character_and_money(self):
  req=self.request();bad=copy.deepcopy(req['Bundle']['DataList'][0]);bad['ProductTid']['Id']=99999999;req['Bundle']['DataList'].append(bad)
  self.rejected(req,3)
 def test_character_bundle_quantity_two_remains_rejected_atomically(self):
  self.rejected(self.request(count=2),17)
 def test_wrong_account_keeps_sql_unchanged(self):
  req=self.request();req['AccountUid']=self.uid+99;before=self.snapshot()
  with self.assertRaises(ProtocolError):self.call(req)
  self.assertEqual(before,self.snapshot())
 def test_expansion_insufficient_for_two_distinct_characters_rolls_back(self):
  req=self.request();second=self.request(103950037)['Bundle']['DataList'][0];req['Bundle']['DataList'].append(second)
  self.rejected(req,4)
 def test_removed_preexpansion_is_red_on_same_real_product(self):
  # Explicit negative control: the reviewed earlier failure mode, with fixed
  # product/SQL expectations rather than expectations inferred from the code.
  text=(ARGS.backend/'session_inventory.py').read_text('utf8')
  loops=[n for n in ast.walk(ast.parse(text)) if isinstance(n,ast.For) and ast.unparse(n.iter)=='expansions.items()']
  self.assertEqual(1,len(loops));node=loops[0];lines=text.splitlines(keepends=True)
  lines[node.lineno-1:node.end_lineno]=['        pass\n']
  text=''.join(lines).replace('if not (kind==3 and template in expansions):','if True:')
  env={'__name__':'shop_no_preexpansion_negative'};exec(compile(text,'removed-preexpansion-negative','exec'),env)
  # This real catalog bundle lists the character before its slot; the live
  # 103958017 product lists the slot first and would not expose this mutation.
  # Evaluate the historical product strictly inside its declared sale window.
  tid=1039950030;stamp=int(by_id('M1ProductData')[tid]['StartTime'])+1
  env['ticks']=lambda:stamp
  with patch.object(rpc,'purchases',env['purchases']):
   result=self.rejected(self.request(tid),4)
  with patch('session_inventory.ticks',return_value=stamp):
   self.assertEqual(1,self.call(self.request(tid))[0]['Result'])
  self.results.append(dict(case='removed_preexpansion_expected_red',product=tid,simulated_time_inside_catalog_sale_window=stamp,
   expected_fixed_result=1,actual_mutant_result=result[0]['Result'],rollback_verified=True))

suite=unittest.defaultTestLoader.loadTestsFromTestCase(Slots)
result=unittest.TextTestRunner(verbosity=2).run(suite)
report=dict(passed=result.wasSuccessful(),tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),
 actual_sqlite=True,new_accounts_only=True,candidate_backend=str(ARGS.backend.resolve()),pre_gift_policy=ARGS.pre_gift_policy,
 backend_already_handles_real_direct_slot_bundle=True,backend_source_modified=not ARGS.pre_gift_policy,
 native_ui_gate_reproduced=False,native_game_started=False,original_saves_touched=False,
 content_catalog=str(DATABASE),content_catalog_sha256=hashlib.sha256(DATABASE.read_bytes()).hexdigest(),observations=Slots.results,
 limitations=['Direct 118 catalog character/slot products are covered by existing expansion-before-grant behavior.',
  'Catalog has no Bunch containing character/character-slot items; hypothetical nested content is not a reproduction of the user symptom.',
  'Native shop click/capacity predicate must be examined separately; backend success is not UI purchase acceptance.',
  'User-authorized policy keeps the hard cap and skips unusable character-slot gifts only in effective mixed bundles.'])
slot_tids={t for t,d in by_id('M1SlotExpansionItemData').items() if d['SlotExpansionType']==2}
char_products=[p for p in by_id('M1ProductData').values() if any(v['Item']['Type']==5 for v in p['Items'])]
report['catalog_shape']=dict(character_products=len(char_products),
 character_products_with_slots=sum(any(v['Item']['Type']==3 and v['Item'].get('Reference') and v['Item']['Reference']['TemplateId'] in slot_tids for v in p['Items']) for p in char_products),
 bunches=len(by_id('M1BunchItemData')),
 bunches_with_characters_or_character_slots=[t for t,d in by_id('M1BunchItemData').items() if any(v['Item']['Type']==5 or v['Item']['Type']==3 and v['Item'].get('Reference') and v['Item']['Reference']['TemplateId'] in slot_tids for v in d['SubItemList'])])
ARGS.out.write_text(json.dumps(report,indent=2)+'\n','utf8',newline='\n')
print(json.dumps({k:report[k] for k in ('passed','tests','actual_sqlite','backend_source_modified','native_ui_gate_reproduced')}))
raise SystemExit(0 if result.wasSuccessful() else 1)
