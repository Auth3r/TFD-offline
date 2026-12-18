"""Single-window offline launch/profile adapter. No account or GM UI imports."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import threading
import time
import xml.etree.ElementTree as ET
from contextlib import closing
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parent
NATIVE_MANIFEST=ROOT/'backend/assets/native-entry-manifest-786341.json'
TARGET_SHA='efd81d886e972ab4f2275d4d56b38f13790f18e9dd93d753463c831c948923a9'
PRIVATE_CONTROL_FACTORY_SHA256='50ce398852a31a9bdf783f7ed75628a78dc192325316160ecd0386ecd0bf50d5'
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'backend'))
sys.path.insert(0,str(ROOT/'adapter'))


def no_secondary_ui(event,args):
    if event=='import' and args:
        name=str(args[0])
        forbidden={'tkinter','launcher','launcher_ui','launcher_access','gm_tool','gm_service','multiplayer_ui'}
        if name.split('.')[0] in forbidden or name.rsplit('.',1)[-1] in forbidden:
            raise ImportError('纯离线入口不加载账号或 GM 窗口')
sys.addaudithook(no_secondary_ui)


def local_path(value):
    from python_desktop_adapter import checked_path
    return checked_path(Path(value),within_case=False)


def preferences(*, require_save=True):
    path=ROOT/'config/runtime.local.xml'
    if not path.is_file():raise ValueError('请先选择游戏程序和存档目录。')
    raw=path.read_bytes()
    if len(raw)>65536 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('启动配置无效。')
    doc=ET.fromstring(raw)
    if doc.tag!='OfflineRuntimeSettings':raise ValueError('启动配置版本不匹配。')
    def resolve(name):
        value=doc.findtext(name) or ''
        if not value:raise ValueError('请先选择游戏程序和存档目录。')
        path=Path(value)
        return local_path(path if path.is_absolute() else ROOT/path)
    return {'game':resolve('ClientExecutable'),'save':resolve('SaveDirectory') if require_save else None,
            'echo':doc.findtext('EchoCompatibility','false').lower()=='true'}


def verified_game(exe):
    exe=local_path(exe)
    if not exe.is_file() or exe.name.lower()!='m1-win64-shipping.exe':raise ValueError('请选择正确的 M1 程序。')
    from build_info import TARGET_CLIENT_SHA256
    if TARGET_CLIENT_SHA256!=TARGET_SHA:raise ValueError('后台与新版客户端登记不一致。')
    with exe.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=TARGET_SHA:raise ValueError('客户端版本不匹配，请选择已适配的 786341 版本。')
    return TARGET_SHA


def inspect_profile(directory):
    """Read-only admission; never invoke constructors that recreate a missing DB."""
    directory=local_path(directory)
    if not directory.is_dir():raise ValueError('所选存档目录不存在；不会重新建档或回退到其他目录。')
    manifest=directory/'world-profile-786341.json'
    if not manifest.is_file():
        for name,revision in (('world-profile-785335.json','785335'),('world-profile-782063.json','782063')):
            if (directory/name).is_file():
                raise ValueError('已选择 '+revision+' 旧来源，请先创建并切换到独立测试档。')
        raise ValueError('此目录缺少新版存档归属记录；不会把旧档标记为新档。')
    account_db=directory/'launcher-accounts.sqlite3'
    if not account_db.is_file():raise ValueError('这不是兼容的离线存档目录；旧格式或不完整存档不会被覆盖。')
    def read_db(path,version,query):
        if not path.is_file():raise ValueError('存档文件缺失；不会创建替代进度。')
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok' or db.execute('PRAGMA user_version').fetchone()[0]!=version:
                raise ValueError('存档格式不兼容或完整性检查未通过。')
            return db.execute(query).fetchall()
    rows=read_db(account_db,1,'SELECT account_id,username FROM launcher_accounts')
    if len(rows)!=1:raise ValueError('请选择只包含一份进度的兼容存档目录。')
    aid,name=rows[0]
    if len(aid)!=32 or any(c not in '0123456789abcdef' for c in aid):raise ValueError('离线存档标识无效。')
    try:
        session=json.loads((directory/'licensing/local-session.json').read_text(encoding='utf-8'))
        device=json.loads((directory/'licensing/local-device.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):raise ValueError('存档归属记录缺失；不会改建或覆盖已有进度。') from None
    if session.get('account_id')!=aid or session.get('username')!=name or session.get('device_id')!=device.get('id'):
        raise ValueError('存档归属记录不一致。')
    save=local_path(directory/'saves'/aid/'characters.sqlite3')
    if not save.is_relative_to(directory):raise ValueError('角色存档越出所选目录。')
    game_accounts=read_db(save,23,'SELECT uid,name FROM accounts')
    if len(game_accounts)!=1:raise ValueError('角色进度归属不唯一。')
    with closing(sqlite3.connect(save.as_uri()+'?mode=ro',uri=True)) as db:
        chars=db.execute('SELECT COUNT(*) FROM characters WHERE account_uid=?',(game_accounts[0][0],)).fetchone()[0]
    from world_compat_786341 import FreshWorldProfile786341
    try:FreshWorldProfile786341(SimpleNamespace(path=save),manifest,verified_game_sha256=TARGET_SHA)
    except Exception as exc:raise ValueError('新版存档归属或格式校验未通过；没有改建或覆盖。') from exc
    return dict(directory=str(directory),account_id=aid,username=name,save=str(save),uid=game_accounts[0][0],
                game_name=game_accounts[0][1],characters=chars)


def prepare_profile(directory):
    directory=local_path(directory)
    if not directory.is_dir():raise ValueError('请先在目录选择器中创建并选择存档文件夹。')
    contents=list(directory.iterdir())
    if contents:
        if not (directory/'world-profile-786341.json').exists():
            if any((directory/name).is_file() for name in ('world-profile-785335.json','world-profile-782063.json')):
                from test_profile_copy import source_layout
                source_layout(directory, local_path)
                return dict(directory=str(directory),requires_test_copy=True)
            raise ValueError('所选文件夹非空，且不是已创建的 786341 新版存档。新建存档请进入空文件夹后再点“选择此目录”；原文件未改动。实际选择：'+str(directory))
        result=inspect_profile(directory)
        save_launcher_settings(result,preferences(require_save=False)['game'])
        return result
    game=preferences(require_save=False)['game']
    game_sha=verified_game(game)
    from world_compat_786341 import prepare_fresh_account
    # The API owns its lock and requires a still-empty root; never wrap it in a second lock.
    prepare_fresh_account(ROOT/'backend',directory,directory/'world-profile-786341.json',
                          verified_game_sha256=game_sha,purpose='tester-local')
    result=inspect_profile(directory)
    if result['characters']!=0:raise ValueError('新建存档没有保持原生零角色起点。')
    save_launcher_settings(result,game)
    return result


def save_launcher_settings(profile,game):
    """Keep V71's real settings/backup layout without loading its Tk launcher."""
    from datetime import datetime, timezone
    from licensing_core import atomic
    directory=Path(profile['directory'])
    value={'username':profile['username'],'exe':str(game),'diagnostics_enabled':False}
    path=directory/'launcher-settings.json'
    backups=directory/'settings-backups'
    backups.mkdir(exist_ok=True)
    (directory/'runs').mkdir(exist_ok=True)
    if path.exists():
        old=path.read_bytes()
        if json.loads(old)==value:return value
        stamp=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
        with (backups/(stamp+'.json')).open('xb') as output:output.write(old)
    atomic(path,(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf8'))
    return value


def validate_components():
    from python_desktop_adapter import load_config,validate_inputs
    validate_inputs(load_config(ROOT/'config/python-backend.local.xml'))


def controlled_validation(config, run, *, check_only=False):
    """An absent private test context keeps the normal public launch path."""
    path=ROOT/'config/controlled-validation.local.json'
    if not path.exists():return None
    raw=local_path(path).read_bytes()
    if len(raw)>8192:raise ValueError('受控验证记录过大。')
    context=json.loads(raw.decode('utf-8-sig'))
    if (not isinstance(context,dict) or set(context)!={'schema','factory_path'}
            or context['schema']!='tfd.private-launcher-controlled-validation.v1'
            or not isinstance(context['factory_path'],str)
            or not Path(context['factory_path']).is_absolute()):
        raise ValueError('受控验证记录无效。')
    factory=local_path(context['factory_path'])
    if not factory.is_file() or factory.suffix!='.py':raise ValueError('受控验证支持缺失。')
    with factory.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=PRIVATE_CONTROL_FACTORY_SHA256:
            raise ValueError('受控验证支持与已审代码不一致。')
    import importlib.util
    spec=importlib.util.spec_from_file_location('_tfd_private_controlled_validation',factory)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.create_control(ROOT,config,run,check_only=check_only)


def waypoint_diagnostic_output(directory, run):
    # This diagnostic build only records a manually selected, verified test copy.
    test_profile = ROOT/'data/test-launcher'
    if directory != test_profile:
        return None
    from python_desktop_adapter import AdapterError
    try:
        test_profile = local_path(test_profile)
        from test_profile_copy import _marker
        _marker(test_profile, local_path)
        return str(run/'waypoint-diagnostic.jsonl')
    except (OSError, ValueError, AdapterError):
        return None


def launch_config():
    prefs=preferences();profile=inspect_profile(prefs['save'])
    exe=prefs['game']
    verified_game(exe)
    # This is the same settings record exposed in data/launcher, consumed here
    # after synchronizing it with the shared configuration and verified account.
    settings=save_launcher_settings(profile,exe)
    from local_licensing import LocalLicenseClient
    client=LocalLicenseClient(ROOT/'backend',prefs['save'])
    if not client.restore() or client.account.account_id!=profile['account_id']:raise ValueError('所选进度无法恢复本地会话。')
    client.validate_local()
    try:
        config=dict(exe=settings['exe'],data=str(prefs['save']),account_id=profile['account_id'],username=settings['username'],
            ticket=secrets.token_urlsafe(36),authorization=client.runtime_session(),
            native_entry_manifest=str(NATIVE_MANIFEST),
            world_profile_manifest=str(prefs['save']/'world-profile-786341.json'))
        return config,prefs,profile
    finally:client.close()


def isolated_game_arguments(original,user_dir,run):
    """Keep the old package's explicit UserDir while reusing the sealed native entry."""
    user_dir=local_path(user_dir)
    user_dir.mkdir(parents=True,exist_ok=True)
    def arguments(exe,login_port,local_appdata=None):
        argv=original(exe,login_port,local_appdata)
        if any(p.is_file() and p.stat().st_size for p in user_dir.glob('**/GameUserSettings.ini')):
            argv=[value for value in argv if value not in ('-windowed','-ResX=1280','-ResY=720')]
        argv.extend(('-SaveToUserDir','-UserDir='+str(user_dir)+os.sep,'-abslog='+str(run/'client-native.log')))
        return argv
    return arguments


def configure_echo(enabled):
    from launcher_runtime import LauncherService
    LauncherService._offline_echo=bool(enabled)
    if getattr(LauncherService,'_offline_echo_wrapped',False):return
    original=LauncherService.unknown_game_request
    def unknown(service,procedure,body):
        result=original(service,procedure,body)
        if result is None and service._offline_echo:
            service.event('GameService','echo_unknown_empty_envelope',procedure=procedure,no_business_claim=True)
            return b''
        return result
    LauncherService.unknown_game_request=unknown
    LauncherService._offline_echo_wrapped=True


def emit(run,state,**fields):
    values=dict(pid=str(os.getpid()),run=str(run),state=state)
    values.update({k:str(v).lower() if isinstance(v,bool) else str(v) for k,v in fields.items()})
    print(ET.tostring(ET.Element('offline',values),encoding='unicode'),flush=True)


def main(action,run_directory,directory=''):
    run=local_path(run_directory)
    if not run.is_relative_to(ROOT/'logs/runs'):raise ValueError('本轮目录不属于当前启动器。')
    run.mkdir(parents=True,exist_ok=True)
    result=dict(action=action,pid=os.getpid(),game_started=False,success=False)
    control=None
    try:
        validate_components()
        if action=='prepare-profile':
            result['requested_directory']=str(directory)
            result.update(profile=prepare_profile(directory),success=True)
        elif action=='account-info':
            result.update(profile=inspect_profile(directory),success=True)
        elif action in ('prepare-test-profile','use-test-profile'):
            from test_profile_copy import prepare_test_profile, use_test_profile
            operation=prepare_test_profile if action=='prepare-test-profile' else use_test_profile
            result.update(profile=operation(ROOT,directory,local_path=local_path,
                preferences=preferences,inspect_profile=inspect_profile),success=True)
        elif action=='import-legacy':
            from legacy_import import migrate
            request=json.loads(directory)
            result.update(profile=migrate(request['source'],request.get('expected_game_name',''),request.get('source_fingerprint','')),success=True)
        elif action=='inspect-legacy':
            from legacy_import import candidates
            result.update(profile={'candidates_json':json.dumps(candidates(directory),ensure_ascii=False)},success=True)
        elif action=='rename-profile':
            from client_state import rename_profile
            if len(directory)>32768:raise ValueError('改名请求过长。')
            result.update(profile=rename_profile(ROOT,json.loads(directory),local_path=local_path,
                                                inspect_profile=inspect_profile),success=True)
        elif action in ('launch','launch-plan'):
            config,prefs,profile=launch_config()
            result['profile']=dict(directory=profile['directory'],save=profile['save'],characters=profile['characters'])
            os.environ['GPW_OFFLINE_PROFILE_ROOT']=str(prefs['save'])
            prepared_control=controlled_validation(config,run,check_only=action=='launch-plan')
            if action=='launch':control=prepared_control
            import launcher_runtime as runtime
            if prepared_control is None:
                from client_state import prepare_client_state,environment
                client_state=prepare_client_state(ROOT,profile)
                for name,folder in environment(client_state).items():os.environ[name]=str(folder)
                runtime.game_arguments=isolated_game_arguments(runtime.game_arguments,client_state['user'],run)
            elif action=='launch-plan':
                client_state={'user':Path(prepared_control['user_dir']),'local':Path(prepared_control['local_appdata'])}
            else:
                # The already-reviewed owned adapter supplies its own E-drive
                # environment and UserDir; never append a second game UserDir.
                client_state={'user':control.user,'local':Path(control.local_appdata)}
            if action=='launch-plan':
                result.update(success=True,authentication_prepared=True,echo=prefs['echo'],
                    arguments=(runtime.game_arguments(prefs['game'],17001)+(['-UserDir='+str(client_state['user'])+os.sep] if prepared_control else [])),native_runtime='launcher_runtime.run',
                    native_entry_manifest=config['native_entry_manifest'],
                    world_profile_manifest=config['world_profile_manifest'],
                    target_protocol_revision=786341,target_game_sha256=TARGET_SHA)
                result['client_user_dir']=str(client_state['user'])
                result['client_local_appdata']=str(client_state['local'])
            else:
                stop=threading.Event()
                def watch():
                    while not stop.wait(0.2):
                        if (run/'stop-requested').exists():stop.set()
                threading.Thread(target=watch,daemon=True).start()
                def event(kind,**values):
                    text=values.get('text','').replace('启动器账号','离线存档').replace('账号','存档')
                    if kind=='started':result['game_started']=True
                    emit(run,kind,message=text,gamePid=values.get('pid',0))
                runtime.emit=event
                configure_echo(prefs['echo'])
                diagnostic_output = waypoint_diagnostic_output(prefs['save'], run)
                if diagnostic_output:
                    config['waypoint_diagnostic_output'] = diagnostic_output
                try:
                    if control is None:asyncio.run(runtime.run(config,stop))
                    else:asyncio.run(runtime.run(config,stop,visible=True,deadline=120,owned_process=control))
                finally:
                    stop.set()
                    if control is not None:control.close('launcher controlled validation returned')
                result['success']=True
        else:raise ValueError('未知离线操作。')
        emit(run,'complete',success=True)
        return 0
    except Exception as exc:
        result['error']=str(exc)
        emit(run,'error',message=str(exc))
        return 2
    finally:
        if control is not None:control.close('launcher operation finished')
        doc=ET.Element('offlineResult',action=action,pid=str(os.getpid()),success=str(result['success']).lower(),gameStarted=str(result['game_started']).lower())
        ET.SubElement(doc,'error').text=result.get('error','')
        for key,value in result.get('profile',{}).items():ET.SubElement(doc,key).text=str(value)
        (run/'offline-result.xml').write_bytes(ET.tostring(doc,encoding='utf-8',xml_declaration=True))
        (run/'offline-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
