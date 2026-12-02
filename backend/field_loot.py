"""Local field and monster drops. Issuing a drop never adds inventory.

Only a pickup of an issued object can commit its reward. Receipts and
inventory deltas share one SQL transaction, so retries cannot award twice.
The native bridge retains the normal box, dropped-item and pickup animations.
"""
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
import random
import re
import threading

from boost_effects import BASE_DROP_FACTOR, T4_DROP_GROUP, boosted_ratio, roll_drop
from inventory_transactions import InventoryTransaction
from protocol import utc_ticks
from runtime_content import by_id, by_name, transient_by_id


@lru_cache(maxsize=1)
def box_catalog():
    result={}
    # Only the small projected box rules remain hot. These full tables are
    # one-time inputs and are not used by any other live gameplay lookup.
    drops=transient_by_id('M1DropItem');groups=transient_by_id('M1DropGroupData')
    # Hit/interaction boxes plus vessel vaults. Mini-game vaults are separate.
    # Native activation validates the trigger; open_box commits key costs.
    for tid,row in by_id('M1FieldObjectData').items():
        if row['ObjectType'] not in (1,2,3) or row['ActivateType']!=1:continue
        variants={0:row['NoneDifficultyDropItem']['Reference']}
        variants.update({r['DifficultyId']['TemplateId']:r['DropItem']['Reference'] for r in row['DifficultiesDropItem']})
        projected={}
        for difficulty,ref in variants.items():
            if ref is None:
                projected[difficulty]=[];continue
            if not ref.get('lookup_verified'):raise ValueError('Unresolved box drop reference')
            entries=[]
            for outer in drops[ref['TemplateId']]['DropItemElementList']:
                group=groups[outer['DropGroupId']['TemplateId']]
                elements=group['DropGroupElementList']
                # These ordinary box groups contain material stacks/currency,
                # with one weighted choice per group. Keep the captured weights.
                if any(e['Item']['Type'] not in (1,3) for e in elements):break
                for e in elements:
                    if not e['NoDrop']:
                        item=e['Item'];r=item['Reference']
                        if not r or not r.get('lookup_verified') or r['TemplateId'] not in by_id(r['ClassName']):
                            raise ValueError('Unresolved box reward')
                    if e['Ratio']<0 or int(e['Ratio'])!=e['Ratio'] or not 0<=e['ValueMin']<=e['ValueMax']<=2**31-1:
                        raise ValueError('Invalid box reward range')
                if not 0<=outer['Ratio']<=10000 or sum(e['Ratio'] for e in elements)<=0:
                    raise ValueError('Unsupported box probability scale')
                entries.append(dict(Ratio=int(outer['Ratio']),Elements=deepcopy(elements)))
            else:
                if entries:projected[difficulty]=entries
        if projected:result[tid]=projected
    return result


@lru_cache(maxsize=1)
def _vault_reward_rules():
    minigames = by_name('M1MiniGameData')
    analyzers = by_id('M1ConsumableItemData')
    rules = {}
    for field_tid, field in by_id('M1FieldObjectData').items():
        if field['ObjectType'] != 1 or field['ActivateType'] != 3:
            continue
        conditions = field['ActivateConditions']
        if len(conditions) != 1 or conditions[0]['Type'] != 1:
            continue
        keys = {}
        for rule in conditions[0]['ParamsByDifficulty']:
            difficulty = rule['DifficultyId']
            params = rule['Params']
            if difficulty['lookup_verified'] and len(params) == 1 and params[0].isdecimal():
                keys[difficulty['TemplateId']] = int(params[0])
        # The basic test rows also refer to timing rings, but their targets
        # are absent from the reviewed client catalog.
        for name in field['ActivateParams']:
            game = minigames.get(name)
            if game is None or game['Type'] != 1 or game['SaveScope'] != 0:
                continue
            for detail in game['DetailDataList']:
                difficulty = detail['FieldDifficulty']
                difficulty_tid = difficulty['TemplateId']
                analyzer_tid = keys.get(difficulty_tid)
                reward = detail['Reward']['Reference']
                if (difficulty['lookup_verified'] and analyzer_tid in analyzers and reward
                        and reward['lookup_verified'] and reward['ClassName'] == 'M1DropItem'):
                    identity = field_tid, game['TemplateId'], difficulty_tid
                    if identity in rules:
                        raise ValueError('Duplicate field vault reward rule')
                    rules[identity] = reward['TemplateId'], analyzer_tid
    return rules


def vault_reward_rule(field_tid, minigame_tid, difficulty):
    """Return the verified drop and analyzer IDs for a native timing ring."""
    identity = field_tid, minigame_tid, difficulty
    if any(type(tid) is not int or tid <= 0 for tid in identity):
        raise ValueError('Invalid field vault identity')
    rule = _vault_reward_rules().get(identity)
    if rule is None:
        raise ValueError('Unsupported field vault, minigame or difficulty')
    return rule


def field_vault_templates():
    return sorted({field for field, _, _ in _vault_reward_rules()})


def field_vault_decoder_keys(map_id, difficulty):
    """Return matching decoder templates for a native outdoor world."""
    if type(map_id) is not int or type(difficulty) is not int or difficulty not in (1, 2):
        return frozenset()
    if by_id('M1MapData').get(map_id, {}).get('Type') != 1:
        return frozenset()
    return frozenset(key for (_, _, mode), (_, key) in _vault_reward_rules().items() if mode == difficulty)


def drop_oid(receipt, index):
    digest = hashlib.sha256(f'{receipt}:{index}'.encode()).digest()
    return str((int.from_bytes(digest[:8], 'big') & ((1 << 62) - 1)) | (1 << 62))


def legacy_monster_receipt(db, uid, receipt, max_objects):
    from monster_experience import ensure_receipts
    ensure_receipts(db)
    if db.execute('SELECT 1 FROM local_monster_exp_receipts WHERE account_uid=? AND receipt=?',
                  (uid, receipt)).fetchone():
        return True
    # Pre-upgrade pickup receipts are keyed by the deterministic object ID.
    ids = [drop_oid(receipt, i) for i in range(min(max_objects, 512))]
    if not ids:
        return False
    placeholders = ','.join('?' for _ in ids)
    return db.execute(f'SELECT 1 FROM local_drop_receipts WHERE account_uid=? AND drop_oid IN ({placeholders}) LIMIT 1',
                      (uid, *ids)).fetchone() is not None


class FieldLoot:
    def __init__(self,store,uid,run_id):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',run_id):raise ValueError('Invalid launch id')
        self.store=store;self.uid=uid;self.run_id=run_id
        self.lock=threading.RLock();self.issued={};self.objects={}
        self.weapon_oids = set()
        self.component_revisions = None
        self.component_drop_rate = 0

    def issue(self,receipt,field_tid,difficulty,world):
        if not isinstance(receipt,str) or not receipt.startswith(self.run_id+':') or not re.fullmatch(r'[A-Za-z0-9:._-]{1,200}',receipt):
            raise ValueError('Drop receipt is from another launch')
        if type(field_tid) is not int or type(difficulty) is not int or not isinstance(world,str) or not world:
            raise ValueError('Invalid field drop request')
        variants=box_catalog().get(field_tid,{})
        config=variants.get(difficulty,variants.get(0))
        if config is None:raise ValueError('Unsupported field box or difficulty')
        return self._issue(receipt,('box',field_tid,difficulty,world),config,world)

    def issue_vault(self, receipt, field_tid, minigame_tid, difficulty, world):
        from monster_loot import configs

        if not isinstance(receipt, str) or not receipt.startswith(self.run_id + ':') or not re.fullmatch(r'[A-Za-z0-9:._-]{1,200}', receipt):
            raise ValueError('Vault receipt is from another launch')
        if not isinstance(world, str) or not world:
            raise ValueError('Missing vault world')
        drop_tid, _ = vault_reward_rule(field_tid, minigame_tid, difficulty)
        identity = ('field_vault', field_tid, minigame_tid, difficulty, world)
        return self._issue(receipt, identity, configs([drop_tid]), world)

    def open_box(self,receipt,field_tid,difficulty,world):
        # Issuance and a key debit share a durable receipt. Picking up each
        # resulting object has its own transaction and cannot award twice.
        from interaction_inventory import consume
        with self.lock:
            existed=receipt in self.issued
            rows=self.issue(receipt,field_tid,difficulty,world)
            identity=json.dumps([field_tid,difficulty,world],separators=(',',':'))
            try:
                with self.store.connection() as db:
                    db.execute('BEGIN IMMEDIATE')
                    db.execute("CREATE TABLE IF NOT EXISTS local_field_box_receipts (account_uid INTEGER NOT NULL,receipt TEXT NOT NULL,request_json TEXT NOT NULL,result_json TEXT NOT NULL,PRIMARY KEY(account_uid,receipt))")
                    old=db.execute('SELECT request_json,result_json FROM local_field_box_receipts WHERE account_uid=? AND receipt=?',(self.uid,receipt)).fetchone()
                    if old:
                        if old['request_json']!=identity:raise ValueError('Box receipt context mismatch')
                        result=json.loads(old['result_json'])
                    else:
                        tx=InventoryTransaction(db,self.uid,1)
                        data=by_id('M1FieldObjectData')[field_tid]
                        for rule in data['ActivateConditions']:
                            if rule['Type']==0:continue
                            if rule['Type']!=2:raise ValueError('Unsupported box activation condition')
                            selected=next((v for v in rule['ParamsByDifficulty'] if v['DifficultyId']['TemplateId']==difficulty),None)
                            if selected is None or len(selected['Params'])!=1:raise ValueError('Missing box key rule')
                            consume(tx,int(selected['Params'][0]),1)
                        result=dict(rows=rows,notices=[(p,b.hex()) for p,b in tx.flush()])
                        db.execute('INSERT INTO local_field_box_receipts VALUES(?,?,?,?)',
                            (self.uid,receipt,identity,json.dumps(result,separators=(',',':'))))
                result['notices']=[(p,bytes.fromhex(b)) for p,b in result['notices']]
                return result
            except Exception:
                if not existed:
                    self.issued.pop(receipt,None)
                    for row in rows:self.objects.pop(row['oid'],None)
                raise

    def issue_monster(self,receipt,request,world,*,context=None):
        from monster_loot import configs,boss_kill_rule,boss_world_risk,kill_content
        if not isinstance(receipt,str) or not receipt.startswith(self.run_id+':') or not re.fullmatch(r'[A-Za-z0-9:._-]{1,200}',receipt):
            raise ValueError('Monster receipt is from another launch')
        level=request.get('monster_level');category=request.get('category');spawn=request.get('spawn_tid')
        subtypes=request.get('subtypes');tids=request.get('drop_tids')
        if type(level) is not int or not 1<=level<=10000 or type(category) is not int or not 0<=category<=255:
            raise ValueError('Invalid monster level/category')
        if type(spawn) is not int or spawn<0 or not isinstance(subtypes,list) or len(subtypes)>64 or any(type(v) is not int or not 0<=v<=255 for v in subtypes):
            raise ValueError('Invalid monster spawn context')
        monster_tid=request.get('monster_tid',0);boss_kill=request.get('boss_kill',False)
        if type(monster_tid) is not int or monster_tid<0 or type(boss_kill) is not bool:
            raise ValueError('Invalid monster identity')
        if boss_kill:
            risk_cost = boss_world_risk(monster_tid, context)
            request = dict(request, risk_cost=risk_cost)
            drop_tid,_,_=boss_kill_rule(monster_tid,level,risk_cost=risk_cost)
            tids=[drop_tid] if drop_tid is not None else []
        config=configs(tids) if tids else []
        if not boss_kill and not tids and request.get('kill_event') is not True:raise ValueError('Missing native monster drop rows')
        source = (kill_content(tids, context) if request.get('kill_event') is True
                  and not boss_kill and receipt.endswith(':whole') else None)
        identity=('monster',tuple(tids),level,category,spawn,tuple(subtypes),monster_tid,boss_kill,world,source)
        scopes = None
        if source and source[0] == 7 and any(g['DropGroupType'] == T4_DROP_GROUP for g in config):
            from instance_catalog import wave_drop_sources
            names = wave_drop_sources(context['map_sub_data']['Id'])
            scopes = tuple(sorted(set.intersection(*(names[t] for t in tids))))
            identity += (scopes,)
        return self._issue(receipt,identity,config,world,request,source=source,scopes=scopes)

    def death_context(self, receipt):
        return self.issued[receipt][2]

    def equipped_drop_rate(self, tx):
        # Generation checks avoid copying the entire loadout on every eligible kill.
        revisions = tuple(tuple(row) for row in tx.db.execute(
            "SELECT collection_key,revision,updated_at FROM account_collections WHERE account_uid=? "
            "AND collection_key IN ('equipment_inventory','gear_growth') ORDER BY collection_key", (self.uid,)))
        if revisions != self.component_revisions:
            from boost_effects import component_weapon_drop_rate
            self.component_drop_rate = component_weapon_drop_rate(tx)
            self.component_revisions = revisions
        return self.component_drop_rate

    def weapon_roll_snapshot(self, db, receipt, identity, max_objects, when, source, scopes):
        from boost_effects import event_bonuses, rate, weapon_drop_factor
        from session_state import read, write
        key = 'monster-weapon-roll:' + receipt
        signature = hashlib.sha256(json.dumps(identity, separators=(',', ':')).encode()).hexdigest()
        old = read(db, self.uid, key, 0, None)
        if old is not None:
            if old['request'] != signature:
                raise ValueError('Monster weapon drop receipt context changed')
            return old['factor'], old['time']
        factor = BASE_DROP_FACTOR
        if not legacy_monster_receipt(db, self.uid, receipt, max_objects):
            tx = InventoryTransaction(db, self.uid)
            rotation = (event_bonuses(tx, source[0], scopes, source[1], when, drop_groups=True)
                        if source else {})
            personal = rate(tx, 8, when) + self.equipped_drop_rate(tx)
            factor = weapon_drop_factor(personal, rotation.get(T4_DROP_GROUP, 0))
        write(db, self.uid, key, 0, dict(request=signature, factor=factor, time=when))
        return factor, when

    def _issue(self,receipt,identity,config,world,monster=None,*,source=None,scopes=None):
        with self.lock:
            old=self.issued.get(receipt)
            if old:
                if old[0]!=identity:raise ValueError('Drop receipt reused with different context')
                return deepcopy(old[1])
            if len(self.issued)>=100000:raise ValueError('World drop limit reached')
            has_weapon = monster is not None and any(g.get('DropGroupType') == T4_DROP_GROUP for g in config)
            when = utc_ticks() if source or has_weapon else None
            if has_weapon:
                with self.store.connection() as db:
                    db.execute('BEGIN IMMEDIATE')
                    factor, when = self.weapon_roll_snapshot(db, receipt, identity, len(config), when, source, scopes)
                    weapon_oids = set()
                    rows = self.roll_objects(receipt, config, monster, factor, weapon_oids=weapon_oids)
                self.weapon_oids.update(weapon_oids)
            else:
                rows = self.roll_objects(receipt, config, monster, BASE_DROP_FACTOR)
            for row in rows:self.objects[row['oid']]=dict(row,world=world,receipt=receipt)
            # Keep the first issue time across retries, even if the progress channel is busy.
            self.issued[receipt]=(identity,rows,(*source, when) if source else None)
            return deepcopy(rows)

    def roll_objects(self, receipt, config, monster, factor, *, weapon_oids=None):
        rng=random.Random(int.from_bytes(hashlib.sha256((str(self.uid)+':'+receipt).encode()).digest(),'big'))
        rows=[]
        for group in config:
            ratio = group['Ratio']
            if factor != BASE_DROP_FACTOR and group.get('DropGroupType') == T4_DROP_GROUP:
                ratio = boosted_ratio(ratio, factor)
            if not roll_drop(rng, ratio):continue
            choice=rng.randrange(sum(int(e['Ratio']) for e in group['Elements']))
            for e in group['Elements']:
                choice-=int(e['Ratio'])
                if choice>=0:continue
                if not e['NoDrop']:
                    count=rng.randint(int(e['ValueMin']),int(e['ValueMax']))
                    if count:
                        oid = drop_oid(receipt, len(rows))
                        row=dict(oid=oid,kind=e['Item']['Type'],tid=e['Item']['Reference']['TemplateId'],count=count)
                        if monster:
                            row.update(enchant=e['EnchantLv'],lucky=e['Lucky'],quality_group=group.get('QualityGroup'))
                            if row['kind']==2:
                                from monster_loot import equipment_level
                                row['level']=equipment_level(row['tid'],monster['monster_level'],group['DropTid'],
                                    monster['category'],monster['subtypes'],monster['spawn_tid'],rng,
                                    monster.get('monster_tid',0),monster.get('boss_kill',False),risk_cost=monster.get('risk_cost'))
                        if oid in self.objects:raise ValueError('Drop identifier collision')
                        if weapon_oids is not None and group.get('DropGroupType') == T4_DROP_GROUP:
                            weapon_oids.add(oid)
                        rows.append(row)
                break
        if len(rows)>512:raise ValueError('Too many drop objects')
        return rows

    def acquire(self,oid,world):
        with self.lock:
            drop=self.objects.get(oid)
            if not drop or drop['world']!=world:raise ValueError('Drop was not issued in this world')
            raw=json.dumps(drop,sort_keys=True,separators=(',',':'))
            with self.store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                old=db.execute('SELECT request_json,result_json FROM local_drop_receipts WHERE account_uid=? AND drop_oid=?',(self.uid,oid)).fetchone()
                if old:
                    if old['request_json']!=raw:raise ValueError('Drop identity mismatch')
                    result=json.loads(old['result_json']);result['replayed']=True
                    from boost_effects import current_boost_notice
                    tx = InventoryTransaction(db, self.uid)
                    result['notices'] = [(p, current_boost_notice(tx, bytes.fromhex(h)) if p == 154 else bytes.fromhex(h))
                                         for p, h in result['notices']]
                    return result
                tx=InventoryTransaction(db,self.uid,1)
                from boost_effects import CURRENCY_BUFF_TYPES, combined_rates, currency_amount
                rates = None
                death = self.death_context(drop['receipt'])
                if death and drop['kind'] == 1 and drop['tid'] in CURRENCY_BUFF_TYPES:
                    from monster_experience import death_bonus
                    bonus = death_bonus(tx, drop['receipt'], death, pickup=True)
                    if bonus:
                        rates = combined_rates(tx, dict(bonus['bonuses']))
                count=currency_amount(tx,drop['kind'],drop['tid'],drop['count'],rates=rates)
                tx.grant(drop['kind'],drop['tid'],count,drop.get('level',0),
                    quality_group=drop.get('quality_group'),enchant=drop.get('enchant',0))
                if oid in self.weapon_oids:
                    from boost_effects import spend_weapon_boosts
                    spend_weapon_boosts(tx, count)
                notices=tx.flush()
                result=dict(oid=oid,replayed=False,kind=drop['kind'],tid=drop['tid'],count=count,notices=[(p,b.hex()) for p,b in notices])
                db.execute('INSERT INTO local_drop_receipts(account_uid,drop_oid,request_json,result_json) VALUES(?,?,?,?)',
                    (self.uid,oid,raw,json.dumps(result,separators=(',',':'))))
                result['notices']=notices
                return result
