"""Standalone client dispatcher. No command in this entry auto-starts the game."""
import json
from pathlib import Path
import sys

from edition import OPEN_SOURCE


def authorization_check():
    from local_licensing import LocalLicenseClient as LicenseClient
    value=json.loads(sys.stdin.readline(16384))
    from app_paths import APP_DIR
    client=LicenseClient(APP_DIR,value['data'])
    if value['action']=='login': claims=client.login(value['username'],value['password'])
    elif value['action']=='restore': claims=client.restore()
    elif value['action']=='logout': client.forget(); claims=None
    else: raise ValueError('Unsupported authorization check')
    print(json.dumps({'ok':True,'account_id':claims['sub'] if claims else None,
        'device_id':client.device_id,'game_started':False},ensure_ascii=False),flush=True)


def connection_check():
    from app_paths import APP_DIR
    from local_licensing import LocalLicenseClient as LicenseClient
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=APP_DIR/'data/launcher')
    args=p.parse_args()
    result=LicenseClient(APP_DIR,args.data).connection_check()
    print(json.dumps({'ok':result['ok'],'game_started':False},ensure_ascii=False),flush=True)




def self_check():
    import argparse
    import sqlite3
    import tkinter as tk
    import frida
    import cryptography
    from launcher import Launcher
    import launcher_runtime,gm_tool
    from licensing_core import write_json
    from app_paths import APP_DIR
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,default=APP_DIR/'data/launcher');p.add_argument('--report',type=Path,required=True)
    args=p.parse_args();root=Path(__file__).resolve().parent
    db=root/'evidence/client-update-20261110/content-catalog.sqlite3'
    if '__compiled__' in globals():assert not db.exists()
    window=tk.Tk();window.withdraw();app=Launcher(window,args.data)
    try:
        window.update_idletasks()
        assert app.login_button.cget('text')=='登  录'
        assert app.switch_button.canvas.itemcget(app.switch_button.item,'text')=='退出登录'
        assert not hasattr(app,'update_button') and not hasattr(app,'check_updates')
        assert app.child is None
    finally:
        app.close()
    from app_paths import APP_DIR, APP_EXE, IS_COMPILED, resource_text
    if IS_COMPILED:
        from embedded_text import TEXT_NAMES
        bridges=[name for name in TEXT_NAMES if name.startswith('tools/launcher_')]
        assert not list(root.glob('*.py'))
        # 封闭版把 .js 桥接文件藏进加密文本；开源版按数据文件原样随包解压，不做这条断言。
        if not OPEN_SOURCE: assert not list(root.rglob('*.js'))
    else: bridges=list((root/'tools').glob('launcher_*.js'))
    assert len(bridges)>=17
    if IS_COMPILED and not OPEN_SOURCE:
        from native_guard import configuration
        configuration()
        assert 'schema.sql' in TEXT_NAMES
    else: assert 'CREATE TABLE' in resource_text('schema.sql')
    report={'ok':True,'compiled':'__compiled__' in globals(),'game_started':False,'screenshots_taken':False,
            'online_updates':False,'content_mode':'sealed-local','bundled_content_database':db.exists(),
            'sealed_content_present':(root/'assets/content.sealed').is_file(),
            'bridge_files':len(bridges),'frida':frida.__version__,'cryptography':cryptography.__version__,
            'app_dir':str(APP_DIR),'executable':str(APP_EXE),'resource_dir':str(root)}
    write_json(args.report,report);print(json.dumps(report),flush=True)


def content_check():
    import hashlib, time
    from app_paths import APP_DIR
    from local_licensing import LocalLicenseClient as LicenseClient
    from runtime_content import bind_authorized,rows,by_id,asset_bytes,labels
    from licensing_core import canonical
    value=json.loads(sys.stdin.readline(16384))
    client=LicenseClient(APP_DIR,value['data'])
    # An executable integration probe: any content or authorization request here
    # would prove the new local startup path still depends on the network.
    def no_network(*args, **kwargs): raise AssertionError('Local content check attempted a network request')
    client.request=no_network
    begin=time.monotonic()
    if not client.restore():raise ValueError('请先登录。')
    info=bind_authorized(client).info()
    result={}
    for table,lookup in (('M1CurrencyData',True),('M1PlayerData',True),('M1EquipmentData',True),('M1BalanceData',False)):
        values=rows(table,lookup)
        result[table]={'count':len(values),'sha256':hashlib.sha256(canonical(values)).hexdigest()}
    raw=asset_bytes('assets/support-catalog.json')
    name_keys=[r.get('StringId','') for r in by_id('M1PlayerData').values()]
    print(json.dumps({'ok':True,'info':info,'tables':result,'support_catalog_sha256':hashlib.sha256(raw).hexdigest(),
        'labels':len(labels(name_keys)),'bundled_content_database':False,'game_started':False,
        'network_requests':0,'elapsed_seconds':round(time.monotonic()-begin,3)}),flush=True)


def save_migration_check():
    """Authenticated maintenance probe, sharing the desktop instance lock."""
    from app_paths import APP_DIR
    from local_licensing import LocalLicenseClient as LicenseClient
    from launcher_accounts import Accounts,InstanceLock
    from runtime_content import bind_authorized
    from save_migration import SaveMigration
    value=json.loads(sys.stdin.readline(16384));data=Path(value['data'])
    lock=InstanceLock(data)
    try:
        client=LicenseClient(APP_DIR,data)
        claims=client.restore()
        if not claims:raise ValueError('请先登录本地账号。')
        client.validate_local();bind_authorized(client)
        accounts=Accounts(data);account=client.account
        if account is None:raise ValueError('本地登录记录已失效，请重新登录。')
        accounts.save_path(account)
        migration=SaveMigration(accounts,APP_DIR,lambda:bool(client.validate_local()))
        sources=migration.sources();targets=migration.targets()
        if value.get('action')=='scan':
            result={'sources':[dict(path=str(s.path),name=s.name,characters=s.characters,error=s.error) for s in sources],
                    'targets':[dict(account_id=a.account_id,username=a.username) for a in targets]}
        elif value.get('action')=='migrate':
            source=next((s for s in sources if s.path==Path(value['source']).absolute()),None)
            target=next((a for a in targets if a.account_id==value['target_account_id']),None)
            if source is None or target is None:raise ValueError('来源或目标不在当前目录的扫描结果中。')
            result=migration.execute(migration.plan(source,target),replace=value.get('confirm_replace') is True)
        else:raise ValueError('未知存档迁移操作。')
        print(json.dumps(dict(ok=True,result=result,game_started=False),ensure_ascii=False),flush=True)
    finally:lock.close()


def main():
    from release_integrity import require_release
    require_release()
    for stream in (sys.stdin,sys.stdout,sys.stderr):
        if stream and hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf8')
    mode=sys.argv[1] if len(sys.argv)>1 else ''
    if mode in ('--runtime','--multiplayer-hub','--self-check','--authorization-check','--content-check','--connection-check','--save-migration-check'):
        sys.argv.pop(1)
        if mode=='--runtime':
            from launcher_runtime import main as run
        elif mode=='--multiplayer-hub':
            from multiplayer_host import main as run
        elif mode=='--self-check': run=self_check
        elif mode=='--content-check': run=content_check
        elif mode=='--connection-check':run=connection_check
        elif mode=='--save-migration-check':run=save_migration_check
        else: run=authorization_check
        return run()
    from launcher import main as run
    return run()


if __name__=='__main__':sys.exit(main())
