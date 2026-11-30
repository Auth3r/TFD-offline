"""Authenticate and decode one compiled text resource on demand."""
import zlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from licensing_core import LicenseError, canonical
MAX_TEXT=16*1024*1024

def decode_text(entry, key, name, revision):
    try:
        nonce,ciphertext,size=entry
        if type(size) is not int or not 0<size<=MAX_TEXT or len(ciphertext)>MAX_TEXT:
            raise ValueError('resource size')
        raw=AESGCM(key).decrypt(nonce,ciphertext,canonical(['tfd-resource-v1',revision,name,size]))
        stream=zlib.decompressobj();plain=stream.decompress(raw,size+1)
        if len(plain)!=size or not stream.eof or stream.unused_data or stream.unconsumed_tail:
            raise ValueError('resource length')
        return plain.decode('utf8')
    except Exception as exc:
        raise LicenseError('内置程序资源校验失败，请使用管理员发布的完整 EXE。') from exc
