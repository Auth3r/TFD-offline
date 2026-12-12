"""Reject incomplete cosmetic UI signatures or a gate flag without checked bytes."""
import ast
import copy
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
# Mandatory checks through P8; the ten optional observer signatures are separate.
CHECKED_GROUP_SIZES = (285, 2, 2, 4, 3, 5, 2, 1, 14, 11, 1, 5, 6)
spec = importlib.util.spec_from_file_location('member_checker', os.environ.get('TFD_MEMBER_CHECKER', ROOT/'tools/check-repository.py'))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class CosmeticShopContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = json.loads((ROOT/'backend/assets/native-entry-manifest-782063.json').read_text('utf-8-sig'))['signature_contract']
        cls.bridge = (ROOT/'backend/tools/launcher_bridge.js').read_text('utf-8-sig')

    def errors(self, contract=None, bridge=None):
        selected = self.contract if contract is None else contract
        text = self.bridge if bridge is None else bridge
        return checker.cosmetic_shop_contract_errors(selected,text) + checker.four_ui_contract_errors(selected,text)

    def replace_checked_rows(self, rows):
        calls = list(re.finditer(r'^[ \t]*check\((\[\[\s*(?:0x[0-9a-fA-F]+|\d+).*?\]\])\);', self.bridge, re.M))
        self.assertEqual([len(ast.literal_eval(call[1])) for call in calls], list(CHECKED_GROUP_SIZES))
        groups = []
        offset = 0
        for count in CHECKED_GROUP_SIZES[:-1]:
            groups.append(rows[offset:offset + count])
            offset += count
        groups.append(rows[offset:])
        bridge = self.bridge
        for call, group in reversed(list(zip(calls, groups))):
            bridge = bridge[:call.start(1)] + json.dumps(group, separators=(',', ':')) + bridge[call.end(1):]
        return bridge

    def checked_rows(self):
        calls = re.findall(r'^[ \t]*check\((\[\[\s*(?:0x[0-9a-fA-F]+|\d+).*?\]\])\);', self.bridge, re.M)
        self.assertEqual([len(ast.literal_eval(call)) for call in calls], list(CHECKED_GROUP_SIZES))
        return [row for call in calls for row in ast.literal_eval(call)]

    def test_complete_delivered_contract(self):
        self.assertEqual(self.errors(), [])
        fixture = json.loads((ROOT/'tests/native-entry-782063-fixture.json').read_text('utf8'))
        rows = self.checked_rows()
        self.assertEqual(rows, [[r['rva'], r['prefix16']] for r in fixture['code_entries']])
        self.assertEqual(len(fixture['code_entries']), 341)
        self.assertEqual(len(fixture['vtable_slots']), 203)
        self.assertIn('check([[nameDisplayAccountLoaded.rva,nameDisplayAccountLoaded.signature]]);', self.bridge)
        self.assertIn([0x4551100, '4889542410555657488bec4883ec5048'], rows[:285])

    def test_missing_duplicate_changed_extra_and_malformed_groups(self):
        mutations = {}
        missing = copy.deepcopy(self.contract)
        missing.pop('cosmetic_shop_entry_signatures')
        missing.pop('required_cosmetic_shop_code_entries')
        mutations['missing group'] = missing
        for label in ['missing entry', 'duplicate', 'extra', 'wrong rva', 'wrong bytes',
                      'short bytes', 'reordered', 'wrong count', 'boolean count', 'bad row', 'bad list']:
            c = copy.deepcopy(self.contract)
            rows = c['cosmetic_shop_entry_signatures']
            if label == 'missing entry': rows.pop()
            elif label == 'duplicate': rows[-1] = copy.deepcopy(rows[0])
            elif label == 'extra': rows.append(copy.deepcopy(rows[0]))
            elif label == 'wrong rva': rows[0]['rva'] += 1
            elif label == 'wrong bytes': rows[0]['prefix16'] = '00'*16
            elif label == 'short bytes': rows[0]['prefix16'] = rows[0]['prefix16'][:-2]
            elif label == 'reordered': rows[0], rows[1] = rows[1], rows[0]
            elif label == 'wrong count': c['required_cosmetic_shop_code_entries'] = 7
            elif label == 'boolean count': c['required_cosmetic_shop_code_entries'] = True
            elif label == 'bad row': rows[0] = []
            elif label == 'bad list': c['cosmetic_shop_entry_signatures'] = {}
            mutations[label] = c
        for label, contract in mutations.items():
            with self.subTest(label=label):
                self.assertIn('Native cosmetic shop entry signature profile differs', self.errors(contract))

    def test_flag_requires_exact_unconditional_checked_suffix(self):
        rows = self.checked_rows()
        variants = {}
        variants['missing checked entry'] = self.replace_checked_rows(rows[:-1])
        duplicate = copy.deepcopy(rows); duplicate[-1] = copy.deepcopy(duplicate[-2])
        variants['duplicate checked entry'] = self.replace_checked_rows(duplicate)
        changed = copy.deepcopy(rows); changed[-1][1] = '00'*16
        variants['wrong checked bytes'] = self.replace_checked_rows(changed)
        variants['extra checked entry'] = self.replace_checked_rows(rows + [[0x1234, '00'*16]])
        variants['only original cohort checked'] = self.replace_checked_rows(rows[:285])
        variants['preview group not checked'] = self.replace_checked_rows(rows[:285] + rows[287:])
        variants['obsolete 318-entry cohort checked'] = self.replace_checked_rows(rows[:318])
        variants['checker always accepts'] = self.bridge.replace('if(actual!==expected)throw Error(', 'if(false)throw Error(')
        call = re.search(r'^[ \t]*check\(', self.bridge, re.M)
        variants['conditional checks'] = self.bridge[:call.start()] + ' if(false) ' + self.bridge[call.start():]
        preview_call = list(re.finditer(r'^[ \t]*check\(', self.bridge, re.M))[1]
        variants['conditional preview checks'] = self.bridge[:preview_call.start()] + ' if(false) ' + self.bridge[preview_call.start():]
        variants['missing flag'] = self.bridge.replace('cosmeticShopLookupVerified:true,', '')
        variants['false flag'] = self.bridge.replace('cosmeticShopLookupVerified:true', 'cosmeticShopLookupVerified:false')
        variants['missing preview flag'] = self.bridge.replace('paintPreviewLookupVerified:true,', '')
        variants['false preview flag'] = self.bridge.replace('paintPreviewLookupVerified:true', 'paintPreviewLookupVerified:false')
        returned = re.search(r'return Object\.freeze\(\{[^{}]*\}\);', self.bridge)
        without_return = self.bridge[:returned.start()] + self.bridge[returned.end():]
        variants['flag returned before checks'] = without_return[:call.start()] + returned[0] + '\n' + without_return[call.start():]
        for label, bridge in variants.items():
            with self.subTest(label=label):
                self.assertNotEqual(bridge, self.bridge)
                self.assertTrue(any('central checked gate differs' in error for error in self.errors(bridge=bridge)))

    def test_preview_profile_rejects_missing_malformed_changed_duplicate_order_and_count(self):
        for label in ('missing group', 'missing count', 'missing entry', 'duplicate', 'extra',
                      'wrong rva', 'wrong bytes', 'short bytes', 'reordered', 'wrong count',
                      'boolean count', 'bad row', 'bad list', 'adjusted short list',
                      'adjusted extra list', 'unreviewed slots'):
            contract = copy.deepcopy(self.contract)
            rows = contract['paint_preview_lookup_entry_signatures']
            if label == 'missing group': contract.pop('paint_preview_lookup_entry_signatures')
            elif label == 'missing count': contract.pop('required_paint_preview_lookup_code_entries')
            elif label == 'missing entry': rows.pop()
            elif label == 'duplicate': rows[-1] = copy.deepcopy(rows[0])
            elif label == 'extra': rows.append(copy.deepcopy(rows[0]))
            elif label == 'wrong rva': rows[0]['rva'] += 1
            elif label == 'wrong bytes': rows[0]['prefix16'] = '00'*16
            elif label == 'short bytes': rows[0]['prefix16'] = rows[0]['prefix16'][:-2]
            elif label == 'reordered': rows[0], rows[1] = rows[1], rows[0]
            elif label == 'wrong count': contract['required_paint_preview_lookup_code_entries'] = 1
            elif label == 'boolean count': contract['required_paint_preview_lookup_code_entries'] = True
            elif label == 'bad row': rows[0] = []
            elif label == 'bad list': contract['paint_preview_lookup_entry_signatures'] = {}
            elif label == 'adjusted short list':
                rows.pop(); contract['required_paint_preview_lookup_code_entries'] = 1
            elif label == 'adjusted extra list':
                rows.append(copy.deepcopy(rows[0])); contract['required_paint_preview_lookup_code_entries'] = 3
            elif label == 'unreviewed slots': contract['paint_preview_lookup_vtable_slots'] = []
            with self.subTest(label=label):
                self.assertIn('Native paint preview lookup entry signature profile differs', self.errors(contract))

    def test_four_ui_profiles_reject_each_missing_changed_duplicate_order_or_fake_count(self):
        for name, profile in checker.FOUR_UI_PROFILES.items():
            for defect in ('missing group','missing count','missing entry','duplicate','extra','wrong rva','wrong bytes','reordered','wrong count','boolean count','bad row','bad list','adjusted short list'):
                if len(profile['codes']) < 2 and defect in ('duplicate','reordered'):continue
                contract=copy.deepcopy(self.contract);rows=contract[name+'_entry_signatures']
                if defect=='missing group':contract.pop(name+'_entry_signatures')
                elif defect=='missing count':contract.pop('required_'+name+'_code_entries')
                elif defect=='missing entry':rows.pop()
                elif defect=='duplicate':rows[-1]=copy.deepcopy(rows[0])
                elif defect=='extra':rows.append(copy.deepcopy(rows[0]))
                elif defect=='wrong rva':rows[0]['rva']+=1
                elif defect=='wrong bytes':rows[0]['prefix16']='00'*16
                elif defect=='reordered':rows[0],rows[1]=rows[1],rows[0]
                elif defect=='wrong count':contract['required_'+name+'_code_entries']=999
                elif defect=='boolean count':contract['required_'+name+'_code_entries']=True
                elif defect=='bad row':rows[0]=[]
                elif defect=='bad list':contract[name+'_entry_signatures']={}
                else:rows.pop();contract['required_'+name+'_code_entries']=len(rows)
                with self.subTest(group=name,defect=defect):
                    self.assertIn('Native four UI repair code profile differs: '+name,checker.four_ui_contract_errors(contract,self.bridge))

    def test_four_ui_slots_reject_missing_changed_duplicate_order_or_fake_count(self):
        for name, profile in checker.FOUR_UI_PROFILES.items():
            defects=('unreviewed slots',) if profile['slots'] is None else ('missing group','missing count','missing slot','changed target','duplicate','reordered','fake count','boolean count','bad row','adjusted short list')
            for defect in defects:
                contract=copy.deepcopy(self.contract);rows=contract.get(name+'_vtable_slots')
                if defect=='unreviewed slots':contract[name+'_vtable_slots']=[]
                elif defect=='missing group':contract.pop(name+'_vtable_slots')
                elif defect=='missing count':contract.pop('required_'+name+'_vtable_slots')
                elif defect=='missing slot':rows.pop()
                elif defect=='changed target':rows[0][2]+=1
                elif defect=='duplicate':rows.append(copy.deepcopy(rows[0]))
                elif defect=='reordered':
                    if len(rows)>1:rows.reverse()
                    else:rows[0][1]+=8
                elif defect=='fake count':contract['required_'+name+'_vtable_slots']=999
                elif defect=='boolean count':contract['required_'+name+'_vtable_slots']=True
                elif defect=='bad row':rows[0]={}
                else:rows.pop();contract['required_'+name+'_vtable_slots']=len(rows)
                with self.subTest(group=name,defect=defect):
                    self.assertIn('Native four UI repair vtable profile differs: '+name,checker.four_ui_contract_errors(contract,self.bridge))

    def test_four_ui_central_gate_rejects_flags_bypass_legacy_change_and_missing_slot_check(self):
        self.assertEqual(checker.four_ui_contract_errors(self.contract,self.bridge),[])
        variants=[self.bridge.replace('if(actual!==expected)throw Error(','if(false)throw Error('),
                  self.bridge.replace('required_code_entries:341','required_code_entries:318'),
                  self.bridge.replace('for(const [table,offset,target] of vaultExitVtableSlots)','if(false)for(const [table,offset,target] of vaultExitVtableSlots)')]
        for name,profile in checker.FOUR_UI_PROFILES.items():
            variants.extend([self.bridge.replace(profile['gate']+':true',profile['gate']+':false'),self.bridge.replace(profile['gate']+':true,','')])
        rows=self.checked_rows();rows[0][1]='00'*16;variants.append(self.replace_checked_rows(rows))
        for bridge in variants:
            self.assertNotEqual(bridge,self.bridge)
            self.assertIn('Native four UI repair central checked gate differs',checker.four_ui_contract_errors(self.contract,bridge))

    def test_member_validation_reaches_cosmetic_group(self):
        # Exercise the actual member-validator call, even while unrelated release
        # hashes are being frozen. No external asset/database access or execution.
        policy = json.loads((ROOT/'repository-files.json').read_text('utf-8-sig'))
        blobs = {name: (ROOT/name).read_bytes() for name in policy['files']}
        native = json.loads(blobs['backend/assets/native-entry-manifest-782063.json'].decode('utf-8-sig'))
        native['signature_contract'].pop('cosmetic_shop_entry_signatures')
        blobs['backend/assets/native-entry-manifest-782063.json'] = json.dumps(native).encode()
        errors = checker.validate(blobs, policy)
        self.assertIn('Native cosmetic shop entry signature profile differs', errors)


if __name__ == '__main__':
    unittest.main()
