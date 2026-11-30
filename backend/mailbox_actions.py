"""Account-local narrative and GM mail with transactional delivery and collection."""
from protocol import utc_ticks as now_ticks
from copy import deepcopy
from network_expansion_schemas import schema,response_schema,request_schema
from wire_schemas import defaults,parse,encode
from inventory_transactions import InventoryTransaction
from runtime_content import by_id,by_name,rows
from session_state import read,write
from world_progress import GameReply
from protocol import ProtocolError

PROCEDURES=frozenset((1402,1403,1404,1405,1406,1414,1415))
FIELDS=('itemList','equipItemList','runeItemList','fellowItemList','characterItemList','medalItemList','vehicleItemList')
TYPES={'equipItemList':2,'runeItemList':4,'fellowItemList':12,'characterItemList':5,'vehicleItemList':16}

class MailError(ValueError):
    def __init__(self,reason,message):super().__init__(message);self.reason=reason

def attachments(mail):
    return [(field,item) for field in FIELDS for item in mail[field]]

def store_mail(tx, mail):
    mailbox = tx.read('mailbox')
    last_id = read(tx.db, tx.uid, 'gm-mail-sequence', 0, 0)
    highest = max((row['mailId'] for row in mailbox['mailList']), default=0)
    mail_id = max(mail['startDate'], last_id + 1, highest + 1)
    mail['mailId'] = mail_id
    encode(schema('M1MailInfo'), mail)
    mailbox['mailList'].append(mail)
    mailbox['reason'] = 1
    write(tx.db, tx.uid, 'gm-mail-sequence', 0, mail_id)
    return mail_id


def narrative_template(quest):
    if quest['QuestType'] != 12 or not quest['OutgoingMailId']:
        return None
    template = by_name('M1MailData').get(quest['OutgoingMailId'])
    if (template and template['MailType'] == 3 and template['lookup_verified']
            and template['MailStringId'] and not template['PlatformTypes']):
        return template
    return None


def deliver_quest_mail(tx, quest, template):
    quest_id = quest['TemplateId']
    if read(tx.db, tx.uid, 'quest-narrative-mail', quest_id, None) is not None:
        return
    template_id = template['TemplateId']
    existing = next((row for row in tx.read('mailbox')['mailList']
                     if row['mailType'] == template['MailType'] and row['mailTemplateId']['Id'] == template_id), None)
    if existing is None:
        mail = defaults(schema('M1MailInfo'))
        mail.update(mailType=template['MailType'], mailTemplateId={'Id': template_id}, startDate=now_ticks())
        mail_id = store_mail(tx, mail)
    else:
        mail_id = existing['mailId']
    # The receipt survives the player's deletion of the letter.
    write(tx.db, tx.uid, 'quest-narrative-mail', quest_id, mail_id)


def enqueue(tx,kind,tid,count=1,level=0,title='GM 物品邮件',content='请领取本邮件附件。',sender='GM'):
    from gm_service import ITEM_TABLES,number
    from gm_safety import load
    table=ITEM_TABLES.get(kind)
    if not table or tid not in by_id(table):raise ValueError('未知物品类型或 ID')
    limits=load(tx.db,tx.uid)
    maximum=rows('M1MailMiscData',False)[0]['MailItemCountMax']
    number(count,'数量',1, min(maximum,limits['equipment_count_max']) if kind==2 else limits['grant_count_max'])
    number(level,'等级',0,190)
    if kind in (5,8,9,12,13,15,16) and count!=1:raise ValueError('永久物品每封邮件只能发送一件')
    for text,label,limit in ((title,'标题',80),(content,'正文',1000),(sender,'发件人',32)):
        if not isinstance(text,str) or not text.strip() or len(text.encode('utf-16le'))//2>limit or any(ord(c)<32 and c!='\n' for c in text):
            raise ValueError(label+'为空、过长或含控制字符')
    data=by_id(table)[tid]
    if kind==2:
        from full_gear import catalog
        if not any(r['Tid']==tid for r in catalog()[0]['items']):raise ValueError('技能临时装备不能作为邮件附件')
        level=level or min(r['Level'] for r in data['Lv'])
        if level not in {r['Level'] for r in data['Lv']}:raise ValueError('装备等级不在客户端定义范围内')
    if kind in (5,12,16):level=1
    stamp=now_ticks()
    mail=defaults(schema('M1MailInfo'))
    mail.update(mailType=1,sender=sender.strip(),title=title.strip(),content=content.strip(),startDate=stamp,endDate=stamp+30*86400*10000000)
    append_attachment(mail, kind, tid, count, level)
    mail_id = store_mail(tx, mail)
    return {'邮件 ID':mail_id,'物品 ID':tid,'数量':count,'说明':'邮件已写入当前账号；玩家在游戏邮箱领取后才入背包，有效期 30 天。'}


def append_attachment(mail, kind, tid, count, level):
    maximum = rows('M1MailMiscData', False)[0]['MailItemCountMax']
    start = sum(len(mail[field]) for field in FIELDS)
    slots = count if kind in (2,4,5,12,16) else 1
    if count <= 0 or start + slots > maximum:
        raise ValueError('Mail attachment count exceeds configured range')
    if kind in (2,4,5,12,16):
        field={2:'equipItemList',4:'runeItemList',5:'characterItemList',12:'fellowItemList',16:'vehicleItemList'}[kind]
        structname={2:'M1EquipmentMailItemInfo',4:'M1RuneMailItemInfo',5:'M1CharacterMailItemInfo',12:'M1FellowMailItemInfo',16:'M1VehicleMailItemInfo'}[kind]
        for index in range(start, start + count):
            item=defaults(schema(structname));item.update(index=index,templateId=dict(Id=tid))
            if 'level' in item:item['level']=level
            mail[field].append(item)
    else:
        mail['itemList'].append(dict(index=start,itemTidBox=dict(Type=kind,TemplateId=tid),amount=count,received=False))

def is_visible(mail, now):
    return mail['startDate'] <= now and (not mail['endDate'] or now < mail['endDate'])


def find(tx,mail_id):
    mail=next((m for m in tx.read('mailbox')['mailList'] if m['mailId']==mail_id),None)
    if mail is None or not is_visible(mail, now_ticks()):raise MailError(6,'Mail missing or expired')
    return mail

def grant_attachment(tx,field,item):
    if field in TYPES:kind=TYPES[field];tid=item['templateId']['Id'];count=1
    else:kind=item['itemTidBox']['Type'];tid=item['itemTidBox']['TemplateId'];count=item['amount']
    from inventory_transactions import InventoryFull
    from experience_rewards import UnsupportedReward
    try:
        tx.grant_claim(kind, tid, count, item.get('level', 0), enchant=item.get('enchantLevel', 0) if kind == 4 else 0)
    except InventoryFull as exc:
        raise MailError(9, str(exc)) from exc
    except UnsupportedReward as exc:
        raise MailError(8, str(exc)) from exc


def collect(tx,mail,index=None):
    rows=attachments(mail)
    if index is not None:
        rows=[r for r in rows if r[1]['index']==index]
        if len(rows)!=1:raise MailError(7,'Attachment index is invalid')
    for field,item in rows:
        if item['received']:continue
        grant_attachment(tx,field,item);item['received']=True
    mail['reading']=True

def handle(service,account,proc,body):
    request=parse(request_schema(proc),body);uid=account['AccountUid']
    if request['AccountUid']!=uid:raise ProtocolError('nested mail account mismatch')
    res=response_schema(proc);response=defaults(res);notices=[]
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(uid,)).fetchone():raise MailError(3,'Unknown account')
            mailbox=tx.read('mailbox')
            if proc in (1402,1403,1404,1415):
                mail=find(tx,request['MailId'])
                if proc==1402:mail['reading']=True
                elif proc==1404:
                    if any(not r['received'] for _,r in attachments(mail)):raise MailError(10,'Unclaimed attachments cannot be deleted')
                    mailbox['mailList'].remove(mail)
                elif proc==1415:
                    # GM sends ordinary owned items, never selectable-mail packages.
                    # Do not silently award a different selection than requested.
                    raise MailError(5,'This mail has no selectable attachment')
                else:collect(tx,mail,request['Index'])
                response['Notification']=1
            elif proc==1405:
                typ=request['MailType']
                if typ not in range(9):raise MailError(2,'Invalid mail category')
                targets=[m for m in mailbox['mailList'] if typ in (0,m['mailType'])]
                kept=[m for m in targets if any(not r['received'] for _,r in attachments(m))]
                remove={m['mailId'] for m in targets if m not in kept}
                mailbox['mailList'][:]=[m for m in mailbox['mailList'] if m['mailId'] not in remove]
                response['Notification']=dict(reason=11 if kept else 1,remainMailList=[{'Value':m['mailId']} for m in kept])
            else:
                if proc==1414:
                    ids=[v['Value'] for v in request['MultiMailRequest']['mailIdList']]
                    if not 1<=len(ids)<=100 or len(ids)!=len(set(ids)):raise MailError(5,'Invalid mail batch')
                else:
                    types=[v['Value'] for v in request['MailTypeBundle']['MailTypes']]
                    if not types or len(types)>9 or any(v not in range(9) for v in types):raise MailError(2,'Invalid mail categories')
                    ids=[m['mailId'] for m in mailbox['mailList'] if 0 in types or m['mailType'] in types][:100]
                # Batch is atomic: a full inventory cannot consume a subset then
                # report the entire operation failed. Retry after freeing space.
                for mail_id in ids:collect(tx,find(tx,mail_id))
                if proc==1414:response['Notification']=dict(Results=[dict(Reason=1,MailId=i) for i in ids])
                else:response['Notification']=dict(AccountUid=uid,LastReason=1,ReadMailIdList=[{'Value':i} for i in ids],AttachOnlyMailIdList=[])
            notices=tx.flush();reply=GameReply(encode(res,response),notices);reply.notices_before_reply=True
    except (MailError,ValueError) as exc:
        reason=exc.reason if isinstance(exc,MailError) else 5
        response=defaults(res)
        if proc in (1402,1403,1404,1415):response['Notification']=reason
        elif proc==1405:response['Notification']['reason']=reason
        elif proc==1414:response['Notification']['Results']=[dict(Reason=reason,MailId=v['Value']) for v in request['MultiMailRequest']['mailIdList'][:100]]
        else:response['Notification'].update(AccountUid=uid,LastReason=reason)
        service.event('GameService','mail_rejected',procedure=proc,reason=reason,mail_id=request.get('MailId',0),attachment_index=request.get('Index',-1),detail=str(exc))
        return GameReply(encode(res,response))
    service.event('GameService','mail_saved',procedure=proc,mail_id=request.get('MailId',0),attachment_index=request.get('Index',-1))
    return reply
