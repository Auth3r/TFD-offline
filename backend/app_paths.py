"""Separate bundled read-only resources from persistent installation files."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import sys

from edition import OPEN_SOURCE

IS_COMPILED = '__compiled__' in globals()
SOURCE_DIR = Path(__file__).resolve().parent
RESOURCE_DIR = SOURCE_DIR
APP_EXE = Path(sys.argv[0]).resolve() if IS_COMPILED else Path(sys.executable)
APP_DIR = APP_EXE.parent if IS_COMPILED else SOURCE_DIR
AUTH_DATA = APP_DIR/'authorization-data' if IS_COMPILED else SOURCE_DIR/'authorization_server/state'

# Source-only, opt-in reference to the21 omitted resources. Installation files,
# native bridge text and authorization state always remain in the local source.
RESOURCE_ROOT_ENV = 'TFD_OFFLINE_RESOURCE_ROOT'
EXTERNAL_SOURCE_IDENTITY = 'b06c05b07980b1406747b72467ac67e27382c07c24df5207a335015e51556b55'
EXTERNAL_MANIFEST_SHA256 = '6edd3cde75957a7d7b7beb33f3ba3d1aeb098fb94099c5dd8ef361696fe75fae'
SOURCE_MANIFEST_SHA256 = 'd7510b8bca17c7f268c98857d22f4a6078fceadb1c13052832c78fbb98ea193b'
EXTERNAL_RESOURCE_FILES = frozenset()
RESOURCE_BINDING = None


def _source_resource_binding(value):
    manifest_path=SOURCE_DIR/'external-assets.json'
    raw=manifest_path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EXTERNAL_MANIFEST_SHA256:
        raise ValueError('Reviewed external resource manifest changed')
    doc=json.loads(raw)
    source_raw=(SOURCE_DIR/'source-manifest.json').read_bytes()
    if (hashlib.sha256(source_raw).hexdigest()!=SOURCE_MANIFEST_SHA256
        or json.loads(source_raw).get('final_source_identity_sha256')!=EXTERNAL_SOURCE_IDENTITY
        or doc.get('schema')!='tfd.external-runtime-assets.v1'
        or doc.get('source_identity_sha256')!=EXTERNAL_SOURCE_IDENTITY
        or doc.get('source_manifest')!='backend/source-manifest.json'
        or doc.get('source_code_only') is not True
        or not isinstance(doc.get('files'),list) or len(doc['files'])!=21):
        raise ValueError('External resource manifest identity or complete21-member contract differs')
    root=Path(value) if value is not None else SOURCE_DIR
    if not root.is_absolute() or '..' in root.parts:
        raise ValueError('TFD_OFFLINE_RESOURCE_ROOT requires an explicit absolute resource directory')
    for current in (root,*root.parents):
        if current.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('External resource root contains a reparse point')
    root=root.resolve(strict=True)
    if not root.is_dir():raise ValueError('External resource root is not a directory')
    names=set();verified=[]
    for row in doc['files']:
        name=row.get('path')
        if not isinstance(name,str) or '\\' in name:
            raise ValueError('Unsafe external resource member path')
        relative=PurePosixPath(name)
        if (relative.is_absolute() or '..' in relative.parts or relative.as_posix()!=name
            or len(relative.parts)<3 or relative.parts[0]!='backend'
            or relative.parts[1] not in ('assets','evidence')):
            raise ValueError('Unsafe external resource member path')
        local=PurePosixPath(*relative.parts[1:]).as_posix()
        if local in names:raise ValueError('Duplicate external resource member')
        names.add(local);path=root.joinpath(*relative.parts[1:])
        try:
            for current in (path,*path.parents):
                if current==root.parent:break
                if current.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise ValueError('External resource member contains a reparse point')
            metadata=path.lstat()
        except FileNotFoundError as error:
            raise ValueError('Source runtime resources are missing; set TFD_OFFLINE_RESOURCE_ROOT explicitly to the reviewed complete resource root') from error
        if (not stat.S_ISREG(metadata.st_mode)
            or type(row.get('bytes')) is not int or metadata.st_size!=row['bytes']
            or not isinstance(row.get('sha256'),str) or len(row['sha256'])!=64):
            raise ValueError('External resource member path, size or digest metadata differs: '+local)
        with path.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
        if actual!=row['sha256']:raise ValueError('External resource SHA256 differs: '+local)
        verified.append(dict(relative=local,bytes=metadata.st_size,sha256=actual))
    return root,frozenset(names),dict(root=str(root),source_identity_sha256=EXTERNAL_SOURCE_IDENTITY,
        external_manifest_sha256=EXTERNAL_MANIFEST_SHA256,members=verified,read_only=True)


_resource_root=os.environ.get(RESOURCE_ROOT_ENV)
if IS_COMPILED:
    if _resource_root is not None:raise ValueError('External resource binding is source-only')
elif _resource_root is not None:
    RESOURCE_DIR,EXTERNAL_RESOURCE_FILES,RESOURCE_BINDING=_source_resource_binding(_resource_root)


def resource_text(relative):
    if IS_COMPILED and not OPEN_SOURCE:
        from release_integrity import require_release
        require_release()
        if relative.startswith('tools/launcher_') or relative=='tools/probe_all_tables.js':
            from runtime_content import provider
            provider()
        from embedded_text import get_text
        return get_text(relative)
    root=RESOURCE_DIR if relative in EXTERNAL_RESOURCE_FILES else SOURCE_DIR
    return (root/relative).read_text(encoding='utf8')
