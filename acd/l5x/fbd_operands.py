"""Resolve a counted FBD IRef/ORef operand within its routine's declared scope."""
import re
import struct


def qualified_tag(cursor, name, tag, scope):
    if not name.startswith('&'):
        return name
    address = re.fullmatch(r'&([0-9a-fA-F]{8})(:[0-9]+:[IO])', name)
    if not address or len(tag) < 12 or struct.unpack_from('<HH',tag,8) != (63,0x6b):
        raise ValueError('Unsupported FBD module tag address')
    rows = cursor.execute("SELECT m.comp_name,m.record FROM comps m JOIN comps mc ON mc.object_id=m.parent_id "
        "WHERE m.object_id=? AND m.record_type!=512 AND mc.record_type!=512 "
        "AND mc.comp_name='RxMapDeviceCollection' AND mc.parent_id=?", (int(address[1],16),scope)).fetchall()
    if len(rows) != 1 or len(rows[0][1]) < 12 or struct.unpack_from('<HH',rows[0][1],8) not in ((166,0x69), (169,0x69), (174,0x69)):
        raise ValueError('Unresolved FBD module address in the controller scope')
    mod = rows[0][0]
    if not mod or mod.startswith('$'):
        raise ValueError('Missing FBD module display name')
    return mod + address[2]


def scoped_tag(cur, routine, oid):
    rows = cur.execute("SELECT t.comp_name,t.record,tc.parent_id FROM comps t JOIN comps tc ON tc.object_id=t.parent_id "
        "JOIN comps r ON r.object_id=? JOIN comps rc ON rc.object_id=r.parent_id "
        "WHERE t.object_id=? AND t.record_type!=512 AND tc.record_type!=512 AND rc.record_type!=512 "
        "AND r.record_type!=512 AND tc.comp_name='RxTagCollection' AND rc.comp_name='RxRoutineCollection' "
        "AND (tc.parent_id=rc.parent_id OR tc.parent_id IN "
        "(SELECT object_id FROM comps WHERE parent_id=0 AND record_type=256))",
        (routine,oid)).fetchall()
    if len(rows) != 1:
        raise ValueError('Unresolved FBD operand scope')
    return rows[0]


def operand(cur, routine, revision, raw, *, start=None):
    if start is None:
        start = {1:96, 2:100}.get(revision)
    if start is None or len(raw) < start+4 or raw[start:start+3] != bytes.fromhex('ff fe ff'):
        raise ValueError('Unsupported FBD operand extent')
    size = raw[start+3]
    if size == 255 or len(raw) != start+4+size*2:
        raise ValueError('Invalid counted FBD operand')
    text = raw[start+4:].decode('utf-16-le')
    if re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)', text):
        return text
    symbol = r'@([0-9a-fA-F]{8})@'
    index = r'(\[[0-9]+\])?'
    token = re.fullmatch(symbol + index + r'(?:\.(?:' + symbol + index + r'(?:\.([0-9]+))?|([0-9]+)))?',text)
    if token is None:
        raise ValueError('Unsupported FBD operand syntax')
    name, tag, tag_scope = scoped_tag(cur, routine, int(token[1],16))
    base = qualified_tag(cur, name, tag, tag_scope) + (token[2] or '')
    if token[6] is not None:
        return base + '.' + token[6]
    if token[3] is None:
        return base
    if len(tag)<46 or struct.unpack_from('<HH',tag,8) not in ((63,0x338),(63,0x68),(63,0x6b)):
        raise ValueError('Unsupported FBD tag member layout')
    type_id = int.from_bytes(tag[42:46],'little')
    members = cur.execute("SELECT m.comp_name FROM comps m JOIN comps tc ON tc.object_id=m.parent_id "
        "WHERE m.object_id=? AND m.record_type!=512 AND tc.record_type!=512 "
        "AND tc.comp_name='RxTypeMemberCollection' AND tc.parent_id=?", (int(token[3],16),type_id)).fetchall()
    if len(members)!=1:
        raise ValueError('FBD member does not belong to its referenced tag type')
    suffix = token[4] or ''
    if token[5] is not None:
        if token[2] and (len(tag) < 38 or int(token[2][1:-1]) >= int.from_bytes(tag[26:30], 'little')
                         or any(tag[30:38])):
            raise ValueError('FBD tag element outside its declared dimension')
        suffix += '.' + token[5]
    return base + '.' + members[0][0] + suffix
