"""Exercise the actual whitelist and source assembly without starting a game."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import types
import unittest

ROOT=Path(__file__).resolve().parents[1]
BACKEND=ROOT/'backend'

class RemainingNativeBundle(unittest.TestCase):
    def assemble(self,has_character=True):
        tree=ast.parse((BACKEND/'launcher_runtime.py').read_text(encoding='utf-8-sig'))
        constant_names={'CLIENT_SHA256','BUILD27471502_CLIENT_SHA256','BUILD27471502_REVISION','BUILD27255315_CLIENT_SHA256','BUILD27255315_REVISION','BUILD27437619_CLIENT_SHA256','BUILD27437619_REVISION','NATIVE_DISABLED_MODULES','NATIVE_LOAD_ORDER'}
        constants=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constant_names for t in n.targets)]
        approval=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='preview_entry_approved')
        reader=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='entry_bridge_reader')
        def resource_text(name):return (BACKEND/name).read_text(encoding='utf-8-sig')
        context=dict(ROOT=BACKEND,Path=Path,json=json,hashlib=hashlib,original_resource_text=resource_text,IS_COMPILED=False)
        exec(compile(ast.Module(body=[*constants,approval,reader],type_ignores=[]),'<actual-entry-reader>','exec'),context)
        config={'native_entry_manifest':str(BACKEND/'assets/native-entry-manifest-786341.json')}
        digest='efd81d886e972ab4f2275d4d56b38f13790f18e9dd93d753463c831c948923a9'
        native=json.loads(Path(config['native_entry_manifest']).read_bytes())
        self.assertTrue(context['preview_entry_approved'](native))
        missing=dict(native);missing.pop('test_release_entry_approval')
        self.assertFalse(context['preview_entry_approved'](missing))
        changed=dict(native);changed['test_release_entry_approval']=dict(native['test_release_entry_approval'],version='0.7.0')
        self.assertFalse(context['preview_entry_approved'](changed))
        with self.assertRaisesRegex(ValueError,'Unsupported native entry'):
            context['entry_bridge_reader'](config,client_sha256='0'*64)
        read,scope=context['entry_bridge_reader'](config,client_sha256=digest)
        self.assertFalse(scope['controlled_validation_only'])
        self.assertTrue(scope['preview_entry_approved'])
        blocks=[]
        for node in ast.walk(tree):
            for field in ('body','orelse','finalbody'):
                body=getattr(node,field,None)
                if isinstance(body,list) and any(isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='source' for t in n.targets) for n in body):blocks.append(body)
        body=next(block for block in blocks if any(isinstance(n,ast.AugAssign) and isinstance(n.target,ast.Name) and n.target.id=='source' for n in block))
        first=next(i for i,n in enumerate(body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='source' for t in n.targets))
        last=next(i for i,n in enumerate(body) if isinstance(n,ast.AugAssign) and isinstance(n.target,ast.Name) and n.target.id=='source' and 'native_bridge_bundle_ready' in ast.unparse(n))
        context.update(resource_text=read,ticket='synthetic',has_character=has_character,service=types.SimpleNamespace(account_uid=1),run_id='source-assembly-only',
                       profile_type=types.SimpleNamespace(protocol_revision=786341),
                       field_map_ids=[],weapon_paint_defaults={},multiplayer_config=None,multiplayer=None,waypoint_file=None,
                       solo_recruitment=None,rotation_catalog={},shop_visibility={},
                       weekly_binding=None,recommendation_rules={},infiltration_presets=lambda:[],field_boxes=[],field_vaults=[],out=Path('synthetic-run'),observer=None)
        exec(compile(ast.Module(body=body[first:last+1],type_ignores=[]),'<actual-runtime-source-assembly>','exec'),context)
        return context['source'],scope,read

    def test_only_reviewed_modules_are_assembled_and_name_gate_precedes_native_use(self):
        native=json.loads((BACKEND/'assets/native-entry-manifest-786341.json').read_bytes())
        enabled={r['relative'] for r in native['enabled_modules']}
        deliberately_off={'tools/launcher_'+name+'.js' for name in (
            'content_calendar_bridge','creation_trace','initialization_observer','luna_observer','zz_diag','zz_ints',
            'multiplayer_matching_bridge','multiplayer_profile_bridge','multiplayer_room_bridge','multiplayer_social_bridge')}
        self.assertEqual(set(native['disabled_modules']),deliberately_off)
        for has_character in (False,True):
            with self.subTest(has_character=has_character):
                source,scope,read=self.assemble(has_character)
                self.assertEqual(set(scope['enabled_modules']),enabled)
                for name in enabled:self.assertEqual(source.count(read(name)),1,name)
                for name in native['disabled_modules']:
                    self.assertNotIn((BACKEND/name).read_text(encoding='utf-8-sig'),source,name)
                    self.assertTrue(read(name).startswith('// Native feature unavailable'),name)
                self.assertLess(source.index('const LauncherEntrySignatures'),source.index(read('tools/launcher_name_display_bridge.js')))
                self.assertLess(source.index(read('tools/launcher_name_display_bridge.js')),source.index(read('tools/launcher_progress_bridge.js')))
                self.assertNotIn("resource_text('tools/launcher_content_calendar_bridge.js')",source)

    def test_real_assembled_javascript_compiles(self):
        node=shutil.which('node')
        if not node:raise unittest.SkipTest('node unavailable; complete source-bundle syntax was not checked')
        temporary=ROOT/'.repo-review/temp';temporary.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary) as work:
            target=Path(work)/'actual-assembled-bundle.js';target.write_text(self.assemble()[0],encoding='utf-8',newline='\n')
            result=subprocess.run([node,'--check',str(target)],capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

if __name__=='__main__':unittest.main()
