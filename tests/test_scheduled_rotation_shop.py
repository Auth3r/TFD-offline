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

# Fixed reference rows transcribed from the supplied official-server screenshots:
# kind, native item id, grant amount, voucher price, weekly limit.
# These are independent purchase expectations, not generated from eta.OFFERS.
REFERENCE_OFFERS=(
    ((3,264015020,1,60,1),(3,261511013,40,15,7),
     (3,261521205,200,6,5),(3,262020204,12,4,5),
     (3,262020203,12,4,5),(3,262020202,36,4,5),
     (3,262020201,72,4,5),(3,261021176,13000,4,5),
     (3,261021175,10000,4,5),(3,262020002,1,3,10),
     (3,262060001,8,3,5),(3,262060003,80,3,5)),
    ((3,264015020,1,60,1),(3,264015002,1,60,1),
     (3,261511013,40,15,5),(3,261521205,200,6,5),
     (3,262020204,12,4,5),(3,262020203,12,4,5),
     (3,262020202,36,4,5),(3,262020201,72,4,5),
     (3,261021176,13000,4,5),(3,261021175,10000,4,5),
     (3,262060001,8,3,5),(3,262060003,80,3,5)),
    ((1,1,300000,2,300),(1,4,30000,2,300),
     (3,261521205,200,6,300),(3,261511012,250,6,300),
     (3,261021176,13000,4,300),(3,261021175,10000,4,300),
     (3,263503006,20,3,90),(3,262060001,8,3,300),
     (3,262060003,80,3,300),(3,263060050,1,150,5),
     (3,263080002,10,10,300)),
)
# Ordinary material offers avoid relying on slot-expansion presentation callbacks.
PURCHASE_CASES={0:(193810002,261511013,40,15),
                1:(193811003,261511013,40,15),
                2:(193812003,261521205,200,6)}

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

    def item(self,category=1,count=1,*,shop=None,product=None):
        bundle_schema=dict(request_schema(602))['Bundle']
        item_schema=dict(bundle_schema)['DataList'][1]
        row=defaults(item_schema)
        row['ShopTemplateId']['Id']=193791010+category if shop is None else shop
        row['ProductTid']['Id']=PURCHASE_CASES[category][0] if product is None else product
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
        before=self.snapshot();result=self.call(self.request(self.item(1)),stamp=None)
        self.assertEqual(result[0]['Result'],1 if opened else 17)
        if not opened:self.assertEqual(before,self.snapshot())
        self.observations.append(dict(case='actual_current_utc',utc_ms=ms,opened=opened,result=result[0]['Result'],clock_patched=False))

    def test_friday_open_and_monday_exclusive_utc_boundaries(self):
        self.assertEqual(datetime.fromtimestamp((FRIDAY-EPOCH)/10000000,tz=timezone.utc).weekday(),4)
        for stamp,opened in [(FRIDAY-1,False),(FRIDAY,True),(FRIDAY+OPEN*10000-1,True),(FRIDAY+OPEN*10000,False)]:
            with self.subTest(stamp=stamp):
                if opened:self.assertEqual(1,self.call(self.request(self.item()),stamp)[0]['Result'])
                else:self.reject_unchanged(self.request(self.item()),17,stamp)
        self.assertEqual(self.count(263040002),970)

    def test_fixed_reference_is_reused_and_retired_product_history_is_not_reused(self):
        self.reject_unchanged(self.request(self.item(1,shop=193790011,product=193801001)),3)
        self.reject_unchanged(self.request(self.item(0,product=193811003)),3)
        self.reject_unchanged(self.request(self.item(1,product=99999999)),3)
        self.assertEqual(1,self.call(self.request(self.item(1)),FRIDAY+8*WEEK*10000)[0]['Result'])

    def test_all_three_categories_debit_only_their_actual_tokens(self):
        for category,case in PURCHASE_CASES.items():
            with self.subTest(category=category):
                product,reward,amount,cost=case;coin=263040001+category
                item=self.item(category);self.assertEqual(product,item['ProductTid']['Id'])
                balances={tid:self.count(tid) for tid in (263040001,263040002,263040003)}
                before=self.count(reward)
                result=self.call(self.request(item));self.assertEqual(1,result[0]['Result'])
                self.assertEqual(before+amount,self.count(reward))
                for token,count in balances.items():self.assertEqual(count-(cost if token==coin else 0),self.count(token))
                self.assertEqual([dict(ItemTid=dict(Type=3,TemplateId=reward),Count=amount)],result[0]['AcquireList'])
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
        self.assertEqual(925,self.count(263040002));self.reject_unchanged(self.request(self.item()),17)
        next_friday=FRIDAY+WEEK*10000
        self.assertEqual(1,self.call(self.request(self.item(1,count=5)),next_friday)[0]['Result'])
        self.assertEqual(850,self.count(263040002))
        self.reject_unchanged(self.request(self.item(1)),17,next_friday)

    def test_invasion_offer_uses_its_seven_per_week_limit(self):
        self.assertEqual(1,self.call(self.request(self.item(0,count=7)))[0]['Result'])
        self.store=Store(self.path);self.service.store=self.store
        self.assertEqual(895,self.count(263040001));self.reject_unchanged(self.request(self.item(0)),17)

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
        self.assertEqual((len(catalog['rotations']),len(catalog['shops']),len(catalog['products'])),(1,3,35))
        self.assertEqual(original,by_id('M1ProductData')[185000042])
        products={p['TemplateId']:p for p in catalog['products']}
        shops={s['TemplateId']:s for s in catalog['shops']}
        self.assertEqual(catalog['rotations'],[[193791010,193791011,193791012]])
        for category,offers in enumerate(REFERENCE_OFFERS):
            expected_ids=[193810001+category*1000+i for i in range(len(offers))]
            self.assertEqual([r['TemplateId'] for r in shops[193791010+category]['Items']],expected_ids)
            for tid,(kind,item,amount,price,limit) in zip(expected_ids,offers):
                p=products[tid];part=p['Items'][0]
                self.assertEqual((part['Item']['Type'],part['Item']['Reference']['TemplateId'],part['Amount'],part['PriceAmount'],p['BuyableCount']),
                                 (kind,item,amount,price,limit))
                self.assertEqual(p['PriceType']['Reference']['TemplateId'],263040001+category)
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
