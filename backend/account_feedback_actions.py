"""Account actions missing in older runs included in the November feedback."""
import json
from functools import lru_cache
from runtime_content import by_id,by_name,rows
from interaction_inventory import Reject,consume
from network_expansion import ticks,period_active
from session_state import read,write
from quest_catalog import completed_quest, completed_quest_ids, saved_quest_rows


_RECRUITMENT_FEATURE = 'solo-recruitment-option-v1'


def load_recruitment_option(store, uid):
    with store.connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_feature_state'").fetchone():
            return None
        return read(db, uid, _RECRUITMENT_FEATURE, 0, None)


def save_recruitment_option(store, uid, option):
    """Commit only the local account's native recruitment preferences."""
    preferences = ('all_language', 'all_region', 'all_latency')
    if type(option) is not dict or set(option) != {'tags', 'mastery', 'characters', *preferences}:
        raise ValueError('Unexpected recruitment option fields')
    tags, characters, mastery = option['tags'], option['characters'], option['mastery']
    limits, = rows('M1SocialTagMiscData', False)
    if type(mastery) is not int or not 0 <= mastery <= limits['MaxMasteryRank']:
        raise ValueError('Invalid recruitment mastery requirement')
    if any(type(option[name]) is not bool for name in preferences):
        raise ValueError('Invalid recruitment preference')
    for values, limit, catalog in ((tags, limits['MaxSocialTagCount'], by_id('M1SocialTagData')),
                                   (characters, limits['MaxRecruitCharacterCount'], by_id('M1PlayerData'))):
        if (type(values) is not list or len(values) > limit
                or any(type(tid) is not int or tid not in catalog or catalog[tid].get('Unused') for tid in values)
                or len(set(values)) != len(values)):
            raise ValueError('Invalid recruitment selection')
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (uid,)).fetchone():
            raise ValueError('Recruitment option account missing')
        if read(db, uid, _RECRUITMENT_FEATURE, 0, None) != option:
            write(db, uid, _RECRUITMENT_FEATURE, 0, option)


def favorites(tx,req):
    row=tx.db.execute('SELECT state_json FROM characters WHERE account_uid=? AND uid=?',(tx.uid,req['CharacterUid'])).fetchone()
    if row is None:raise Reject(3,'Favorite character is not owned')
    state=json.loads(row[0])
    if state.get('Favorites',False)!=req['Favorites']:
        state['Favorites']=req['Favorites']
        tx.db.execute("UPDATE characters SET state_json=?,revision=revision+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE account_uid=? AND uid=?",
                      (json.dumps(state,separators=(',',':')),tx.uid,req['CharacterUid']))
    return 1


def currency_details(tx):
    balances={r[0]:r[1] for r in tx.db.execute('SELECT currency_type,amount FROM account_currencies WHERE account_uid=?',(tx.uid,))}
    internal=by_id('M1CurrencyInternalData');values=[]
    for tid,data in by_id('M1CurrencyData').items():
        refs=[internal[v['TemplateId']] for v in data['InternalCurrencyList']]
        # The offline store has no payment transactions. GM/granted balances
        # belong to the free internal wallet; never invent paid purchases.
        free=next(v['CurrencyInternalType'] for v in refs if not v['Paid'])
        values.extend(dict(Type=v['CurrencyInternalType'],Count=balances.get(tid,0) if v['CurrencyInternalType']==free else 0) for v in refs)
    return dict(AccountUid=tx.uid,DataList=values)


def attendance(tx,proc,req):
    from attendance_progress import attendance_state, credit_event, mark_purchase_day
    from offline_calendar import day_key, eligible_events
    tid=req['EventId']['Id'];now=ticks()
    data=next(eligible_events(tx, 'M1EventAttendanceData', now, event_id=tid), None)
    if data is None:raise Reject(3,'Attendance event is unavailable for this account')
    days=sorted(data['AttendanceInfo'],key=lambda v:v['Days'])
    if not days or len(days)>32767:raise Reject(3,'Invalid attendance calendar')
    infos = tx.read('attendance_counts')['Infos']
    state = credit_event(tx, infos, data, day_key(now)) if proc == 1703 else None
    if state is None:
        state = attendance_state(infos, tid)
    last=state['RewardedIndex']
    if not -1<=last<len(days) or not 0<=state['Count']<=32767:raise Reject(3,'Invalid saved attendance progress')
    if proc==1704:
        count=req['Days']
        if not data['Buyable'] or not 1<=count<=len(days)-(last+1):raise Reject(3,'Invalid attendance purchase count')
        selected=days[last+1:last+1+count]
        # Validate every cost/reward before flushing. The outer transaction
        # rolls back the entire batch if any later purchase cannot be paid.
        for day in selected:
            if not day['PriceList']:raise Reject(3,'Attendance purchase has no price')
            for price in day['PriceList']:
                item=price['Item'];ref=item['Reference'];amount=int(price['Amount'])
                if not ref or not ref['lookup_verified'] or amount<=0:raise Reject(3,'Invalid attendance price')
                if item['Type']==3:consume(tx,ref['TemplateId'],amount)
                elif item['Type']==1:
                    try:tx.currency(ref['TemplateId'],-amount)
                    except ValueError as exc:raise Reject(5,'Insufficient attendance currency') from exc
                else:raise Reject(3,'Unsupported attendance payment')
        state['Count']=max(state['Count'],selected[-1]['Days'])
    else:
        selected=[v for v in days[last+1:] if v['Days']<=state['Count']]
    for day in selected:
        reward=day['Reward'];item=reward['Item'];ref=item['Reference'];amount=int(reward['Amount'])
        if not ref or not ref['lookup_verified'] or amount<=0:raise Reject(3,'Invalid attendance reward')
        # Deliver locally through the ordinary inventory notification/receipt.
        # Reconnecting cannot re-grant an already claimed attendance index.
        tx.grant(item['Type'],ref['TemplateId'],amount,reward['Level'])
    state['RewardedIndex']=last+len(selected)
    if proc==1704:
        mark_purchase_day(tx,tid,now)
    # Native 0x144446700 stores LastRewardIndex as the next unclaimed index.
    # SQL keeps its legacy inclusive last-claimed index; translate only here.
    return dict(EventId=dict(Id=tid),Count=state['Count'],RewardedIndex=last+1,LastRewardIndex=state['RewardedIndex']+1)



def enrolled_path(db, uid, candidates):
    from session_state import ensure
    ensure(db)
    enrolled = {r[0] for r in db.execute('SELECT item_tid FROM local_feature_state WHERE account_uid=? AND feature=?',
                                          (uid, 'beginner-path'))}
    return max((p for p in candidates if p['TemplateId'] in enrolled), key=lambda p: p['TemplateId'], default=None)


def jumping_available(tx,now=None):
    now=ticks() if now is None else now
    active=[v for v in rows('M1JumpingData') if v['Type']==2 and period_active(v['PeriodAdminData'],now)]
    # Keep the chosen route within this activity even after the account gains
    # levels or completes the hard-mode prerequisite. Old activity saves stay.
    selected = enrolled_path(tx.db, tx.uid, active)
    if selected is not None:
        return dict(Tid=dict(Id=selected['TemplateId']),State=2)
    mastery=tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(tx.uid,)).fetchone()
    level=mastery[0] if mastery else 1
    eligible=[]
    for data in active:
        if data['MinMasteryLevel'] and level<data['MinMasteryLevel']:continue
        if data['MaxMasteryLevel'] and level>data['MaxMasteryLevel']:continue
        required=data.get('MustClearQuestData')
        if required and not completed_quest(tx,required['TemplateId']):continue
        eligible.append(data)
    if not eligible:return dict(Tid=dict(Id=0),State=0)
    # A satisfied quest-gated route supersedes its ungated alternative in
    # the captured activity group. No template IDs or level caps are duplicated.
    selected=max(eligible,key=lambda v:(v['GroupId'],bool(v.get('MustClearQuestData')),v['TemplateId']))
    return dict(Tid=dict(Id=selected['TemplateId']),State=0)


@lru_cache(maxsize=None)
def chapter_quests(path_id):
    groups = by_name('M1QuestGroupData', require_lookup=False)
    chapters = []
    for chapter in by_id('M1JumpingData')[path_id]['BeginnerPassChallengeList']:
        group = groups.get(chapter['QuestGroup']['RowName'])
        if group is None or any(not ref.get('lookup_verified') for ref in group['QuestList']):
            raise Reject(0, 'Beginner path quest group is incomplete')
        chapters.append(tuple(ref['TemplateId'] for ref in group['QuestList']))
    return tuple(chapters)


@lru_cache(maxsize=None)
def chapter_members(path_id):
    return frozenset(qid for chapter in chapter_quests(path_id) for qid in chapter)


def current_beginner_path(db, uid):
    now = ticks()
    return enrolled_path(db, uid, (p for p in rows('M1JumpingData') if p['Type'] == 2
                                   and period_active(p['BeginnerPassPeriodAdminData'], now)))


def active_beginner_quests(db, uid, *, for_progress=False):
    path = current_beginner_path(db, uid)
    if path is None:
        return frozenset()
    if for_progress and path['NameString'] == 'Key_UI_BeginnerPath_S4Name1':
        # This campaign accepts the normal and Ultimate forms of the same descendant.
        from storage import selected_player
        player = selected_player(db, uid)
        required = by_name('M1PlayerData')['PLAYER_Bunny']['Group']['TemplateId']
        definition = by_id('M1PlayerData').get(player['template_id']) if player else None
        if definition is None or definition['Group']['TemplateId'] != required:
            return frozenset()
    return chapter_members(path['TemplateId'])


def claim_chapter_rewards(tx, req):
    from inventory_transactions import InventoryFull
    path_id = req['Tid']['Id']
    path = current_beginner_path(tx.db, tx.uid)
    if path is None or path['TemplateId'] != path_id:
        raise Reject(2, 'Beginner path is inactive or belongs to a different route')
    chapters = path['BeginnerPassChallengeList']
    chapter_quests_saved = saved_quest_rows(tx.read('quest_info'), quest_type=14)
    completed = set(completed_quest_ids(chapter_quests_saved))
    claims = tx.read('jumping_chapter_rewards')['Claims']
    received = {(c['OrderIndex'], c['RewardIndex']) for c in claims if c['Tid'] == path_id}
    requested = (req['OrderIndex'], req['RewardIndex']) if 'OrderIndex' in req else None
    if requested is not None:
        chapter = next((c for c in chapters if c['Order'] == requested[0]), None)
        if chapter is None or not 0 <= requested[1] < len(chapter['Rewards']):
            raise Reject(0, 'Invalid chapter reward index')
        if requested in received:return 1
    ready = False
    for chapter, members in zip(chapters, chapter_quests(path_id)):
        order = chapter['Order']
        if requested is not None and order != requested[0]:continue
        if not members or not completed.issuperset(members):continue
        ready = True
        for index, reward in enumerate(chapter['Rewards']):
            key = (order, index)
            if key in received or (requested is not None and key != requested):continue
            item = reward['RewardItem']
            ref = item['Reference']
            if not ref or not ref.get('lookup_verified') or ref['RowName'] != item['Id'] or reward['Count'] <= 0:
                raise Reject(0, 'Invalid chapter reward configuration')
            level = reward['Level']
            try:
                tx.grant_claim(item['Type'], ref['TemplateId'], reward['Count'], level,
                               enchant=level if item['Type'] == 4 else 0)
            except InventoryFull as exc:
                raise Reject(3, str(exc)) from exc
            claims.append(dict(Tid=path_id, OrderIndex=order, RewardIndex=index))
            received.add(key)
    if not ready:raise Reject(4, 'Chapter quests are incomplete')
    return 1


def jumping(tx,req):
    from quest_catalog import initial_quest
    tid=jumping_available(tx)['Tid']['Id'];data=by_id('M1JumpingData').get(tid)
    if not data or not period_active(data['PeriodAdminData'],ticks()):raise Reject(2,'Beginner path period has ended')
    itemset=by_id('M1JumpingItemSetData').get((data.get('ItemSetData') or {}).get('TemplateId'))
    if (data['Type']!=2 or data['JumpingQuestList'] or data['JumpingMissionList'] or not itemset
        or itemset['ItemSetDetailList'] or itemset['ItemRuneSetList']):
        raise Reject(0,'This request is not the captured beginner path enrollment')
    state=tx.read('quest_info');existing={q['QuestId'] for g in state['QuestGroups'] for q in g['QuestInfos']}
    by_kind={g['QuestType']:g for g in state['QuestGroups']}
    for chapter, quest_ids in zip(data['BeginnerPassChallengeList'], chapter_quests(tid)):
        if not chapter['InitialGroup']:continue
        for qid in quest_ids:
            if qid in existing:continue
            kind,quest=initial_quest(qid)
            if kind not in by_kind:
                by_kind[kind]=dict(QuestType=kind,QuestInfos=[]);state['QuestGroups'].append(by_kind[kind])
            by_kind[kind]['QuestInfos'].append(quest);existing.add(qid)
    if read(tx.db,tx.uid,'beginner-path',tid,None) is None:
        write(tx.db,tx.uid,'beginner-path',tid,dict(StartedAt=ticks()))
    return dict(JumpingResultDataList=[dict(Reason=1,JumpingTid=dict(Id=tid),EquipDataList=[])])


def apply(tx,proc,req):
    if proc==110:return favorites(tx,req)
    if proc==605:return currency_details(tx)
    if proc in (1703,1704):return attendance(tx,proc,req)
    if proc==3800:return jumping(tx,req)
    if proc in (3802,3804):return claim_chapter_rewards(tx,req)
    raise ValueError('Unknown account feedback action')
