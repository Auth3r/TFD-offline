"""Persisted research jobs with material debit, cancellation and one-time claim."""
from datetime import datetime, timedelta, timezone
from protocol import utc_ticks as ticks, saved_utc_ticks
import math
from inventory_transactions import InsufficientBalance
from runtime_content import by_id, rows as table_rows
from interaction_inventory import consume,tid,Reject,singleton
from wire_schemas import encode
from shop_research_schemas import RESEARCH_STATUS
from session_state import read as feature_read,write as feature_write


def _event_research_bucket(reset_type, now):
    if reset_type == 0:
        return 'permanent'
    from offline_calendar import day_key
    day = day_key(now)
    if reset_type == 1:
        return f'day:{day}'
    if reset_type == 2:
        weekday = table_rows('M1EventMiscData', False)[0]['WeeklyResetDate']
        if not 0 <= weekday < 7:
            raise ValueError('Invalid weekly event reset day')
        return f'week:{day - (day + 1 - weekday) % 7}'
    if reset_type == 3:
        ym = (datetime(1, 1, 1, tzinfo=timezone.utc) + timedelta(days=day)).strftime('%Y-%m')
        return f'month:{ym}'
    raise ValueError(f'Unsupported event research reset type: {reset_type}')


def _event_research_completed(tx, schedule_tid, research_tid, reset_type, now):
    state = feature_read(tx.db, tx.uid, 'event-research-count', schedule_tid, {})
    rec = state.get(str(research_tid))
    bucket = _event_research_bucket(reset_type, now)
    if not isinstance(rec, dict) or rec.get('period') != bucket:
        return 0
    return int(rec.get('count', 0))


def _record_event_research_completion(tx, schedule_tid, research_tid, reset_type, count, now):
    state = dict(feature_read(tx.db, tx.uid, 'event-research-count', schedule_tid, {}))
    bucket = _event_research_bucket(reset_type, now)
    prev = state.get(str(research_tid))
    old_count = int(prev.get('count', 0)) if isinstance(prev, dict) and prev.get('period') == bucket else 0
    state[str(research_tid)] = {'period': bucket, 'count': old_count + count}
    feature_write(tx.db, tx.uid, 'event-research-count', schedule_tid, state)


def _find_active_event_research(research_tid, now):
    from offline_calendar import enabled as events_ended, event_active
    if events_ended():
        return None, None
    for sched in by_id('M1EventResearchScheduleData').values():
        if not event_active(sched, now):
            continue
        for entry in sched.get('ResearchList', ()):
            ref = entry.get('Research')
            if isinstance(ref, dict) and ref.get('TemplateId') == research_tid:
                return sched, entry
    return None, None


def active_event_research_infos(tx, now):
    from offline_calendar import enabled as events_ended, event_active
    if events_ended():
        return []
    user_type = tx.read('active_user_type')['ActiveUserType']
    infos = []
    for sched in sorted(by_id('M1EventResearchScheduleData').values(), key=lambda r: (r.get('SortId', 0), r['TemplateId'])):
        if not event_active(sched, now):
            continue
        matched = sched['UserType'] in (4, user_type)
        for entry in sched.get('ResearchList', ()):
            ref = entry.get('Research')
            if not isinstance(ref, dict) or ref.get('TemplateId') is None:
                continue
            rtid = ref['TemplateId']
            completed = _event_research_completed(tx, sched['TemplateId'], rtid, entry['ResetType'], now)
            infos.append(dict(
                ResearchTid=dict(Id=rtid),
                CompleteCount=completed,
                IsUserTypeMatched=matched,
                ScheduleTid=dict(Id=sched['TemplateId']),
            ))
    return infos

def repeatable_result(data):
    return data['Repeatable'] and data['ResearchResultItem']['Item']['Type'] in (2,3)


def pay(tx,currency,amount,reason):
    if type(amount) is not int or amount < 0:
        raise ValueError('Invalid research cost')
    try:
        tx.currency(currency, -amount)
    except InsufficientBalance as exc:
        raise Reject(reason, 'Insufficient research currency') from exc


def restore_jobs(tx,state,status,now):
    """Migrate native research snapshots saved by releases without job rows."""
    known={v['Tid'] for v in state['ResearchJobs']}
    pending = [row for row in status['ResearchDataTypeList']
               if row['TemplateId'] not in known and row['ResearchStatus'] in (1, 2)]
    if not pending:
        return
    stamp=tx.db.execute("SELECT updated_at FROM account_collections WHERE account_uid=? AND collection_key='research_status'",(tx.uid,)).fetchone()
    saved_at = saved_utc_ticks(stamp[0], default=now) if stamp else now
    for row in pending:
        t=row['TemplateId'];count=row['RepeatCount']
        if t in known:continue
        if feature_read(tx.db,tx.uid,'research-claimed',t,False):continue
        recipe=by_id('M1ResearchData').get(t)
        if not recipe or not 1<=count<=100 or (not recipe['Repeatable'] and count!=1):continue
        end=now if row['ResearchStatus']==2 else saved_at+max(0,row['RemainTicks'])
        state['ResearchJobs'].append(dict(Tid=t,EndTicks=end,Count=count));known.add(t)


def grant_result(tx,kind,tid,count,level):
    if kind not in (5,12,16):
        tx.grant(kind,tid,count,level);return
    if count!=1:raise Reject(24,'Permanent research result must have count one')
    if kind == 16:
        tx.grant(kind, tid, count, level)
        return
    from gm_inventory import unique
    from item_box_schemas import box
    existed=kind==5 and tx.db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,tid)).fetchone()
    unique(tx,kind,tid)
    if kind==5 and not existed:
        row=tx.db.execute('SELECT uid,template_id,exp,level,max_level,reset_count FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,tid)).fetchone()
        tx.created.append(box(5,dict(zip(('Uid','Tid','Exp','Level','MaxLevel','ResetCount'),row))))


def shorten_job(job, duration, now):
    if duration <= 0 or job['EndTicks'] <= now:
        return False
    job['EndTicks'] = max(now, job['EndTicks'] - duration)
    return True


def apply_clear_bonus(tx, kind, definition, map_id):
    """Apply once inside the owning mission, raid or cycle success transaction."""
    jobs = tx.read('interaction_state')['ResearchJobs']
    if not jobs and not any(r['ResearchStatus'] == 1 for r in tx.read('research_status')['ResearchDataTypeList']):
        return
    from event_promotions import research_clear_ticks
    now = ticks()
    duration = research_clear_ticks(tx, kind, definition['RowName'], map_id, now)
    if duration:
        refresh(tx, now, accelerate_by=duration)


def status_notice(status):
    return 711, encode(RESEARCH_STATUS, status)


def refresh(tx,now=None,*,accelerate_by=0):
    now=ticks() if now is None else now
    state=tx.read('interaction_state');status=tx.read('research_status');status['AccountUid']=tx.uid
    restore_jobs(tx,state,status,now)
    jobs={v['Tid'] for v in state['ResearchJobs']};recipes=by_id('M1ResearchData')
    # Old saves left repeatable materials/equipment in Recipiency forever.
    # Keep the receipt separately so the UI can return to None after claiming.
    for row in status['ResearchDataTypeList']:
        recipe=recipes.get(row['TemplateId'])
        if row['ResearchStatus']==3 and row['TemplateId'] not in jobs and recipe and repeatable_result(recipe):
            feature_write(tx.db,tx.uid,'research-claimed',row['TemplateId'],True)
            row.update(ResearchStatus=0,RemainTicks=0,RemainAccelerationTime=0)
    accelerated = False
    for saved in state['ResearchJobs']:
        if accelerate_by and shorten_job(saved, accelerate_by, now):
            accelerated = True
        row=next((r for r in status['ResearchDataTypeList'] if r['TemplateId']==saved['Tid']),None)
        if row is None:
            row=dict(TemplateId=saved['Tid'],RepeatCount=saved['Count'],RemainAccelerationTime=0)
            status['ResearchDataTypeList'].append(row)
        row['RemainTicks']=max(0,saved['EndTicks']-now)
        row['ResearchStatus']=1 if row['RemainTicks'] else 2
    if accelerated:
        tx.effect_notices.append(status_notice(status))
    return status

def apply(tx,proc,req):
    now=ticks();status=refresh(tx,now)
    if proc==701:return status,[]
    if proc==713:return dict(Infos=active_event_research_infos(tx,now)),[]
    t=tid(req['ResearchTemplateId']);data=by_id('M1ResearchData').get(t)
    if not data:raise Reject(3,'Unknown research recipe')
    if proc in (707,708):
        bookmarks=tx.read('research_bookmarks');bookmarks['AccountUid']=tx.uid;entries=bookmarks['ResearchTemplateIdList']
        found=any(v['Id']==t for v in entries)
        if proc==707 and not found:
            if len(entries)>=singleton('M1ResearchMiscData')['MaxBookMarkCount']:raise Reject(23,'Bookmark limit')
            entries.append(dict(Id=t))
        if proc==708:bookmarks['ResearchTemplateIdList']=[v for v in entries if v['Id']!=t]
        return 1,[]
    row=next((r for r in status['ResearchDataTypeList'] if r['TemplateId']==t),None)
    jobs=tx.read('interaction_state')['ResearchJobs'];job=next((r for r in jobs if r['Tid']==t),None)
    if proc in (702,706):
        if job:raise Reject(2,'Research already active')
        from battle_pass_benefits import research_limit,research_allowed
        if not research_allowed(tx,data,now):raise Reject(26,'Research requires the configured battle-pass grade')
        if len(jobs)>=research_limit(tx,now):raise Reject(15,'Research queue full')
        count=req.get('RepeatCount',1)
        if not 1<=count<=100:raise Reject(24,'Invalid repeat count')
        if not data['Repeatable'] and count!=1:raise Reject(24,'Recipe is not repeatable')
        cond = data.get('Condition')
        if isinstance(cond, dict) and cond.get('Type') == 2:
            sched, entry = _find_active_event_research(t, now)
            if sched is None or entry is None:
                raise Reject(27, 'Event research is not in active period')
            user_type = tx.read('active_user_type')['ActiveUserType']
            if sched['UserType'] not in (4, user_type):
                raise Reject(29, 'Event research condition not met')
            if entry['MaxPeriodCount'] > 0:
                done = _event_research_completed(tx, sched['TemplateId'], t, entry['ResetType'], now)
                if done + count > entry['MaxPeriodCount']:
                    raise Reject(28, 'Event research limit reached')
        reward=data['ResearchResultItem'];ref=reward['Item']['Reference'];kind=reward['Item']['Type']
        if kind==5 and tx.db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,ref['TemplateId'])).fetchone():raise Reject(13,'Character already owned')
        for material in data['ResearchResourceItems']:consume(tx,material['ItemId']['TemplateId'],material['Amount']*count)
        pay(tx,data['ResearchCurrency']['Type'],data['ResearchCurrency']['Price']*count,4)
        seconds=max(0,int(round(data['ResearchTime']*count)))
        job=dict(Tid=t,EndTicks=now+seconds*10000000,Count=count);jobs.append(job)
        if row is None:row=dict(TemplateId=t,RemainTicks=0,ResearchStatus=0,RepeatCount=count,RemainAccelerationTime=0);status['ResearchDataTypeList'].append(row)
        row.update(ResearchStatus=1 if seconds else 2,RepeatCount=count,RemainTicks=seconds*10000000)
    elif proc==704:
        if job is None:raise Reject(6,'Research was not started')
        count=job['Count']
        for material in data['ResearchResourceItems']:tx.grant(3,material['ItemId']['TemplateId'],material['Amount']*count)
        tx.currency(data['ResearchCurrency']['Type'],data['ResearchCurrency']['Price']*count)
        jobs.remove(job);row.update(ResearchStatus=0,RemainTicks=0)
    elif proc in (703,712):
        if job is None:raise Reject(6,'Research was not started')
        if job['EndTicks']<=now:
            # A replay after completion is a no-op: never consume another pack.
            result=dict(AccountUid=tx.uid,ResearchTemplateId=dict(Id=t),Reason=1,RemainTicks=0,ResearchStatus=row['ResearchStatus'],RepeatCount=row['RepeatCount'])
            return result,[status_notice(status)]
        if proc==703:
            misc=singleton('M1ResearchMiscData');price=math.ceil(row['RemainTicks']/10000000/misc['BoostTimeUnit'])*misc['BoostUnitPriceType']['Price']
            pay(tx,misc['BoostUnitPriceType']['Type'],price,10);job['EndTicks']=now
        else:
            acceleration=by_id('M1ResearchAccelerationItemData');reduction_ticks=0
            packs=req['Bundle']['ItemPacks']
            if not 1<=len(packs)<=64:raise Reject(25,'Invalid acceleration item bundle')
            if len({(p['ItemInfo']['Type'],p['ItemInfo']['TemplateId']) for p in packs})!=len(packs):
                raise Reject(25,'Duplicate acceleration item')
            for pack in packs:
                item=pack['ItemInfo'];count=pack['Count'];d=acceleration.get(item['TemplateId'])
                if item['Type']!=3 or not d or not 0<count<=9999:raise Reject(25,'Invalid acceleration item')
                # Native Timespan, already in 100 ns ticks; JSON stores int64 as text.
                duration=int(d['AccelerationValue'])
                if duration<=0:raise Reject(25,'Invalid acceleration duration')
                consume(tx,item['TemplateId'],count);reduction_ticks+=duration*count
            shorten_job(job, reduction_ticks, now)
        refresh(tx,now)
    elif proc==705:
        if job is None:raise Reject(7 if (row and row['ResearchStatus']==3) or feature_read(tx.db,tx.uid,'research-claimed',t,False) else 6,'Research already claimed or absent')
        if job['EndTicks']>now:raise Reject(11,'Research not complete')
        reward=data['ResearchResultItem'];ref=reward['Item']['Reference'];kind=reward['Item']['Type']
        grant_result(tx,kind,ref['TemplateId'],reward['Amount']*job['Count'],reward['Level'])
        cond = data.get('Condition')
        if isinstance(cond, dict) and cond.get('Type') == 2:
            sched, entry = _find_active_event_research(t, now)
            if sched is not None and entry is not None:
                _record_event_research_completion(tx, sched['TemplateId'], t, entry['ResetType'], job['Count'], now)
        jobs.remove(job);row.update(ResearchStatus=0 if repeatable_result(data) else 3,RemainTicks=0,RemainAccelerationTime=0)
        feature_write(tx.db,tx.uid,'research-claimed',t,True)
    else:raise ValueError('Unhandled research operation')
    result=dict(AccountUid=tx.uid,ResearchTemplateId=dict(Id=t),Reason=1,RemainTicks=row['RemainTicks'],ResearchStatus=row['ResearchStatus'],RepeatCount=row['RepeatCount'])
    return result,[status_notice(status)]
