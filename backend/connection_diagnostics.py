"""Readable connection failures without weakening TLS verification."""
import ipaddress,socket,ssl
from urllib.error import URLError
from urllib.parse import urlsplit

def describe(error,url):
    reason=error.reason if isinstance(error,URLError) else error
    if isinstance(reason,ssl.SSLCertVerificationError):
        if getattr(reason,'verify_code',None) in (62,64) or 'mismatch' in str(reason).lower():
            detail='证书与连接地址不匹配，请在验证端重新导出启动器。'
        elif getattr(reason,'verify_code',None)==10:detail='服务器证书已过期，请在验证端重新识别 IP 并更新证书。'
        else:detail='服务器证书不受此启动器信任，请使用同一验证端导出的启动器，并检查系统时间。'
        return f'授权服务：{detail}'
    code=getattr(reason,'winerror',None) or getattr(reason,'errno',None)
    if isinstance(reason,socket.gaierror):detail='域名解析失败。'
    elif isinstance(reason,(TimeoutError,socket.timeout)) or code in (10060,110):
        detail='连接超时，请检查服务器 TCP 端口、云安全组或端口映射。'
    elif isinstance(reason,ConnectionRefusedError) or code in (10061,111):
        detail='连接被拒绝，授权服务尚未监听此端口。'
    elif code in (10065,10051,101,113):detail='网络路由不可达。'
    elif isinstance(reason,ssl.SSLError):detail='HTTPS 握手失败，请检查证书和服务器时间。'
    else:detail='连接失败'+(f'（系统错误 {code}）' if code else '')+'。'
    host=urlsplit(url).hostname
    if host in ('127.0.0.1','localhost','::1'):
        detail+=' 此地址只连接当前电脑；外机请使用验证端导出的启动器。'
    else:
        try:
            if not ipaddress.ip_address(host).is_global:
                detail+=' 当前地址是内网 / 非公网地址，公网外机无法直接连接。阿里云 ECS 请更新验证端，自动读取公网 IP / EIP 后重新导出启动器。'
        except ValueError:pass
    return f'授权服务：{detail}'
