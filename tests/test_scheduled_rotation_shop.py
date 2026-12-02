"""Real ETA purchase wire/SQLite tests; fixture time never changes game policy."""
import argparse,copy,io,json,os,sys,tempfile,types,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
DEFAULT_BACKEND=HERE.parent/'backend'
BACKEND=Path(os.environ.get('TFD_TEST_BACKEND',str(DEFAULT_BACKEND)))
if not (BACKEND/'evidence/client-update-20261117/content-catalog.sqlite3').is_file():
    raise unittest.SkipTest('Reviewed external content required; actual scheduled SQL checks not executed')
sys.path.insert(0,str(BACKEND))
import runtime_content as content
from storage import Store
from inventory_transactions import InventoryTransaction
import rotation_shop as eta
import session_rpc
from protocol import ProtocolError
from network_expansion import ticks
from runtime_content import by_id
from session_rpc_schemas import request_schema,response_schema
from wire_schemas import defaults,encode,parse

EPOCH=621355968000000000
ANCHOR=1704412800000
WEEK=604800000
OPEN=259200000
FRIDAY=EPOCH+(ANCHOR+16*WEEK)*10000

def bind_test_content(assets):
    """Bind the same reviewed read-only catalog/assets used by existing QA."""
    from content_database import ContentDatabase
    source=Path(assets)
    provider=ContentDatabase(source/'evidence/client-update-20261117/content-catalog.sqlite3',assets=source)
    content.local_database=lambda unused:provider
    return provider

if os.environ.get('TFD_TEST_ASSETS'):bind_test_content(os.environ['TFD_TEST_ASSETS'])

class RotationShopSqlTests(unittest.TestCase):
    observations=[]

    def setUp(self):
        # Keep every generated account and journal on the explicit F-drive
        # test directory. No persistent launcher/account configuration is read.
        self.tmp=tempfile.TemporaryDirectory(prefix='eta-sql-',dir=HERE)
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'new-eta-account.sqlite3'
        self.assertEqual(self.path.drive.upper(),'F:')
        self.store=Store(self.path);self.account=self.store.local_account('ETASqlQA')
        self.uid=self.account['AccountUid'];self.store.create_default_player_set(self.uid,106100002)
        self.events=[]
        self.service=types.SimpleNamespace(store=self.store,event=lambda *a,**kw:self.events.append((a,kw)))
        self.fund({263040001:1000,263040002:1000,263040003:1000})

    def fund(self,amounts):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,self.uid)
            for tid,count in amounts.items():tx.grant(3,tid,count)
            tx.flush(notify=False)

    def count(self,tid):
        inventory=Store(self.path).load_collection(self.uid,'material_inventory')['Value']
        return next((r['Count'] for r in inventory['Consumables'] if r['Tid']==tid),0)

    def snapshot(self):
        with self.store.connection() as db:return '\n'.join(db.iterdump())

    def item(self,category=1,week=16,count=1,*,shop=None,product=None):
        bundle_schema=dict(request_schema(602))['Bundle']
        item_schema=dict(bundle_schema)['DataList'][1]
        row=defaults(item_schema)
        row['ShopTemplateId']['Id']=193790010+(week%8)*3+category if shop is None else shop
        row['ProductTid']['Id']=(193800001+(week%8)*4 if category==0 else 193800001+category*1000) if product is None else product
        row['Count']=count
        return row

    def request(self,*items,uid=None):
        req=defaults(request_schema(602));req['AccountUid']=self.uid if uid is None else uid
        req['Bundle']['DataList']=list(items);return req

    def call(self,request,stamp=FRIDAY):
        body=encode(request_schema(602),request)
        self.assertEqual(request,parse(request_schema(602),body))
        if stamp is None:self.reply=session_rpc.handle(self.service,self.account,602,body)
        else:
            with patch('session_inventory.ticks',return_value=stamp):
                self.reply=session_rpc.handle(self.service,self.account,602,body)
        return parse(response_schema(602),self.reply)['Notification']['BuyInfoList']

    def reject_unchanged(self,request,reason,stamp=FRIDAY):
        before=self.snapshot();result=self.call(request,stamp)
        self.assertTrue(all(r['Result']==reason for r in result),result)
        self.assertTrue(all(r['BuyCount']==0 and r['BuyTime']==0 and r['AcquireList']==[] for r in result))
        self.assertFalse(self.reply.notices);self.assertEqual(before,self.snapshot())

    def test_actual_current_utc_uses_real_opening_without_override(self):
        now=ticks();week,opened=eta.period(now);ms=(now-EPOCH)//10000
        weekday=datetime.fromtimestamp(ms/1000,tz=timezone.utc).weekday()
        self.assertEqual(opened,weekday in (4,5,6))
        before=self.snapshot();result=self.call(self.request(self.item(1,week)),stamp=None)
        self.assertEqual(result[0]['Result'],1 if opened else 17)
        if not opened:self.assertEqual(before,self.snapshot())
        self.observations.append(dict(case='actual_current_utc',utc_ms=ms,opened=opened,result=result[0]['Result'],clock_patched=False))

    def test_friday_open_and_monday_exclusive_utc_boundaries(self):
        self.assertEqual(datetime.fromtimestamp((FRIDAY-EPOCH)/10000000,tz=timezone.utc).weekday(),4)
        for stamp,opened in [(FRIDAY-1,False),(FRIDAY,True),(FRIDAY+OPEN*10000-1,True),(FRIDAY+OPEN*10000,False)]:
            with self.subTest(stamp=stamp):
                if opened:self.assertEqual(1,self.call(self.request(self.item()),stamp)[0]['Result'])
                else:self.reject_unchanged(self.request(self.item()),17,stamp)
        self.assertEqual(self.count(263040002),800)

    def test_adjacent_wrong_rotation_membership_and_eight_week_cycle(self):
        for week in (15,17):self.reject_unchanged(self.request(self.item(1,week)),17)
        self.reject_unchanged(self.request(self.item(0,16,product=193801001)),3)
        self.reject_unchanged(self.request(self.item(1,16,product=99999999)),3)
        self.assertEqual(1,self.call(self.request(self.item(1,24)),FRIDAY+8*WEEK*10000)[0]['Result'])

    def test_all_three_categories_debit_only_their_actual_tokens(self):
        products=eta.catalog()[0]
        for category,coin,cost in [(0,263040001,30),(1,263040002,100),(2,263040003,100)]:
            with self.subTest(category=category):
                item=self.item(category);tid=item['ProductTid']['Id'];reward=products[tid]['Items'][0]['Item']['Reference']['TemplateId']
                balances={t:self.count(t) for t in (263040001,263040002,263040003)};before=self.count(reward)
                result=self.call(self.request(item));self.assertEqual(1,result[0]['Result'])
                self.assertEqual(before+1,self.count(reward))
                for token,count in balances.items():self.assertEqual(count-(cost if token==coin else 0),self.count(token))
                self.assertEqual([dict(ItemTid=dict(Type=3,TemplateId=reward),Count=1)],result[0]['AcquireList'])
                self.assertTrue(self.reply.notices_before_reply)

    def test_other_token_or_public_currency_cannot_pay_for_the_product(self):
        with self.store.connection() as db:
            tx=InventoryTransaction(db,self.uid)
            tx.read('material_inventory')['Consumables']=[r for r in tx.read('material_inventory')['Consumables'] if r['Tid']!=263040001]
            tx.currency(5,50000);tx.flush(notify=False)
        self.assertGreater(self.count(263040002),0);self.assertGreater(self.count(263040003),0)
        self.reject_unchanged(self.request(self.item(0)),5)

    def test_five_per_week_survives_reopen_rejects_replay_and_resets_friday(self):
        req=self.request(self.item(1,count=5));self.assertEqual(1,self.call(req)[0]['Result'])
        self.store=Store(self.path);self.service.store=self.store
        self.assertEqual(500,self.count(263040002));self.reject_unchanged(self.request(self.item()),17)
        next_friday=FRIDAY+WEEK*10000
        self.assertEqual(1,self.call(self.request(self.item(1,17,count=5)),next_friday)[0]['Result'])
        self.assertEqual(0,self.count(263040002))
        self.reject_unchanged(self.request(self.item(1,17)),17,next_friday)

    def test_blueprint_quota_is_two_not_the_five_item_category_limit(self):
        self.assertEqual(1,self.call(self.request(self.item(0,count=2)))[0]['Result'])
        self.store=Store(self.path);self.service.store=self.store
        self.assertEqual(940,self.count(263040001));self.reject_unchanged(self.request(self.item(0)),17)

    def test_later_invalid_product_rolls_back_earlier_debit_item_and_history(self):
        self.reject_unchanged(self.request(self.item(1),self.item(2,product=99999999)),3)

    def test_response_encoding_failure_rolls_back_every_sql_change(self):
        before=self.snapshot()
        with patch('session_rpc.encode',side_effect=RuntimeError('late ETA reply encode failure')):
            with self.assertRaisesRegex(RuntimeError,'late ETA reply encode failure'):
                self.call(self.request(self.item(1),self.item(2)))
        self.assertEqual(before,self.snapshot())

    def test_cross_account_request_is_rejected_before_mutation(self):
        other=self.store.local_account('OtherETASqlQA')['AccountUid'];before=self.snapshot()
        with self.assertRaises(ProtocolError):self.call(self.request(self.item(1),uid=other))
        self.assertEqual(before,self.snapshot())

    def test_explicit_offline_catalog_preserves_source_and_fixed_utc_policy(self):
        original=copy.deepcopy(by_id('M1ProductData')[185000042]);catalog=eta.bridge_catalog()
        self.assertEqual((catalog['anchor_ms'],catalog['week_ms'],catalog['open_seconds']),(ANCHOR,WEEK,259200))
        self.assertEqual((len(catalog['rotations']),len(catalog['shops']),len(catalog['products'])),(8,24,38))
        self.assertEqual(original,by_id('M1ProductData')[185000042])
        for p in catalog['products']:
            category=(p['TemplateId']-193800001)//1000
            self.assertEqual(p['PriceType']['Reference']['TemplateId'],263040001+category)
            self.assertEqual(p['Items'][0]['PriceAmount'],30 if category==0 else 100)
            self.assertEqual(p['BuyableCount'],2 if category==0 else 5)
            self.assertEqual((p['ResetType'],p['ResetDayOfWeek'],p['ResetHour']),(2,5,0))

def emit_catalog(path):
    now=ticks();value=dict(catalog=eta.bridge_catalog(),actual_utc_ms=(now-EPOCH)//10000,
                           actual_ticks=now,actual_opened=eta.period(now)[1])
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets',type=Path);parser.add_argument('--emit-catalog',type=Path)
    parser.add_argument('--report',type=Path);args=parser.parse_args()
    if args.assets:bind_test_content(args.assets)
    if args.emit_catalog:emit_catalog(args.emit_catalog)
    else:
        output=io.StringIO();suite=unittest.defaultTestLoader.loadTestsFromTestCase(RotationShopSqlTests)
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
        report=dict(passed=result.wasSuccessful(),tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),
                    actual_sqlite=True,transport_log_only_substituted=True,native_game_started=False,
                    backend=str(BACKEND.resolve()),observations=RotationShopSqlTests.observations,log=output.getvalue())
        if args.report:args.report.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')
        print(output.getvalue());print(json.dumps({k:v for k,v in report.items() if k not in ('observations','log')}))
        raise SystemExit(0 if result.wasSuccessful() else 1)
