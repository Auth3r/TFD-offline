"""Build-pinned wire descriptors used by the offline server's protocol families."""
from functools import lru_cache
import json
from pathlib import Path

from build_info import CLIENT_SHA256


def load_contract(filename, mismatch_message):
    data = json.loads((Path(__file__).parent / 'assets' / filename).read_text(encoding='utf8'))
    if data['source_sha256'] != CLIENT_SHA256:
        raise ValueError(mismatch_message)
    names = {int(key): name for key, name in data['procedures'].items()}
    return data, names


def field_decoder(schema, *, datetime_ticks=True, scalar_kinds=None):
    """Decode fields using the owning capture's nested-type resolver."""
    def field_type(field):
        kind = field['kind']
        if kind == 'struct':
            name = field['struct']
            return 'ticks' if datetime_ticks and name == 'DateTime' else schema(name)
        if kind == 'array':
            inner = field['inner']
            element = schema(inner['struct']) if inner['kind'] == 'struct' else [('Value', field_type(inner))]
            return 'array', element
        if kind == 'i8':
            return 's8'
        if scalar_kinds is not None and kind not in scalar_kinds:
            raise ValueError('Unsupported network property ' + str(field))
        return kind

    return field_type


def schema_resolver(metadata, *, datetime_ticks=True):
    """Keep names, nested structs and the lookup cache local to one capture."""
    @lru_cache(maxsize=None)
    def schema(name):
        if name == 'M1TemplateId':
            return [('Id', 'raw32')]
        return [(field['name'], field_type(field)) for field in metadata[name]['fields']]

    field_type = field_decoder(schema, datetime_ticks=datetime_ticks)
    return schema, field_type
