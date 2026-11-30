"""Bounded local Standalone experiment. Not a complete offline game server.

Unimplemented GameService requests are recorded without a fabricated reply so
their arrival does not tear down the connection. They may remain pending in
the client. SDK outbound traffic is possible; no UI or gameplay is certified.
"""
import argparse
import asyncio
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from login_server import LocalService
from wire_schemas import JOIN_DEDICATED_RESULT, defaults


class DiagnosticService(LocalService):
    def reserve_world(self,account,request):
        from cinematic_replay import reserve as reserve_replay
        replay=reserve_replay(self,account,request)
        if replay is not None:return replay
        from gameplay_catalog import maps
        result=defaults(JOIN_DEDICATED_RESULT);tid=request['MapTemplateId']
        template=maps().get(tid)
        if template is None:
            result['Reason']=4 # Native InvalidMapData.
            return result
        if tid==610006001:
            # The native Laboratory button uses ordinary ClientService 1110,
            # with a Type-5 map and empty subdata. Story maps can share its
            # asset name, so allow this exact template, not the asset or type.
            sub=request['MapSubData']
            if any(sub.values()) or request['Modifiers']:
                return super().reserve_world(account,request)
        elif tid!=610001001:
            if template['Type']!=1:return super().reserve_world(account,request)
            unlocked=self.store.load_unlocked_fields(account['AccountUid'])['Value']['UnlockedFields']
            if tid not in {row['MapTemplateId'] for row in unlocked}:
                result['Reason']=5 # Native NotUnlockedMap; a false CheckUnlock cannot bypass SQL progression.
                return result
            sub=request['MapSubData']
            zones={row['Reference']['TemplateId'] for row in template['BattleZones'] if row['Reference']}
            # EM1MapDifficulty: None=0, Normal=1, Hard=2 (client enum/table).
            # Keep Hard=2 through reservation and world entry as well as Normal.
            # The captured field-difficulty table owns its map and quest gates.
            if (sub['Type']!=0 or sub['Id']!=0 or sub['FieldDifficulty'] not in (0,1,2) or
                sub['BattleZoneId'] not in zones|{0} or request['Modifiers']):
                return super().reserve_world(account,request)
            if sub['FieldDifficulty']==2:
                from world_access import difficulty_allowed
                if not difficulty_allowed(self.store,account['AccountUid'],tid,2):
                    result['Reason']=5
                    return result
            field=next(row for row in unlocked if row['MapTemplateId']==tid)
            if sub['BattleZoneId'] and sub['BattleZoneId'] not in {row['Id'] for row in field['BattleZoneId']}:
                result['Reason']=5
                return result
        result['Reason']=1
        result['SelectedDedicatedServerInfo'].update(
            IpAddr='',Port=7777,MapName=template['AssetName'],MapTemplateId=tid,
            MapSubData=dict(request['MapSubData']),Standalone=True,Private=True,MwIndex=1,
            Oid={'Value':1,'ExtraInfo':'local-diagnostic'})
        self.event('ClientService','synthetic_standalone_allocation',map_template_id=tid,world_runtime_implemented=False)
        return result

    def unknown_game_request(self, procedure, body):
        payload=body.take(len(body.data)-body.pos)
        self.event('GameService','diagnostic_unimplemented_request',procedure=procedure,
                   body_bytes=len(payload),fixture_body_hex=payload[:128].hex())
        return None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--seconds',type=int,default=120)
    parser.add_argument('--visible',action='store_true',help='Show the game window for an explicitly requested local playtest')
    parser.add_argument('--seed-db',type=Path)
    parser.add_argument('--character-template',type=int)
    parser.add_argument('--agit-write-check',action='store_true',
                        help='Invoke original Agit save business methods on the copied diagnostic database')
    parser.add_argument('--client-arg',action='append',default=[])
    args=parser.parse_args()
    maximum=1800 if args.visible else 120
    if not 85<=args.seconds<=maximum:parser.error(f'seconds must be 85..{maximum}')
    if args.agit_write_check and args.seconds<110:parser.error('agit-write-check requires 110..120 seconds')
    if args.seed_db and args.character_template:parser.error('choose seed-db or character-template')
    if not args.seed_db and args.character_template is None:args.character_template=101000001
    args.script=Path(__file__).with_name('probe_game_collections.js')
    args.script_append=[Path(__file__).with_name('probe_progression.js'),Path(__file__).with_name('probe_inventory.js'),
                        Path(__file__).with_name('probe_runes.js')]
    if args.agit_write_check:args.script_append.append(Path(__file__).with_name('probe_agit_updates.js'))
    if __package__:
        from . import probe_original_flow
    else:
        import probe_original_flow
    probe_original_flow.LocalService=DiagnosticService
    asyncio.run(probe_original_flow.run(args))


if __name__=='__main__':main()
