"""Routine-scoped, typed drawing properties in Comments.Dat."""
import struct

_PROPERTIES = {
    'SHEETSIZE': (10, 0xdd6220b4, 'SheetSize',
                  {0: 'Letter - 8.5 x 11 in', 4: 'B - 11 x 17 in', 5: 'C - 17 x 22 in'}),
    'SHEETLAYOUT': (12, 0x0ab426d7, 'SheetOrientation', {0: 'Landscape'}),
}
_KEYS = {name.encode('utf-16-le') + bytes(2): spec for name, spec in _PROPERTIES.items()}


def paper_record(record):
    if record.identifier != 0xfafa:
        return None
    raw = record.record.record_buffer
    if len(raw) < 40 or raw[30:40] != b'S\0H\0E\0E\0T\0':
        return None
    for field, (kind, field_id, name, choices) in _KEYS.items():
        if not raw.startswith(field, 30):
            continue
        length, seq, record_type, tail_size, owner = struct.unpack_from('<IHHHI', raw)
        member_class, member, reserved, identity, flags = struct.unpack_from('<HHIII', raw, 14)
        if (member_class, record_type, identity, flags) != (0x6d, kind, field_id, 0x2400):
            return None
        tail = raw[30 + len(field):]
        value = None
        if (record.len_record == len(raw) + 6 and length == len(raw) - 4
                and seq == reserved == 0 and tail_size == len(tail) == 18
                and tail[:14] == b'\xc4' + bytes(13)):
            value = choices.get(int.from_bytes(tail[14:], 'little'))
        return (owner, member), name, value
    return None


def routine_paper(cursor, oid, properties):
    rows = cursor.execute('SELECT record FROM comps WHERE object_id=? AND record_type!=512',
                          (oid,)).fetchall()
    if len(rows) == 1 and len(rows[0][0]) >= 18:
        raw = rows[0][0]
        revision, scope, owner, member_class, member = struct.unpack_from('<5H', raw, 8)
        if revision in (53, 54) and scope in (0x68, 0x338) and member_class == 0x6d:
            owners = cursor.execute(
                "SELECT r.object_id FROM comps r JOIN comps c ON c.object_id=r.parent_id "
                "WHERE c.comp_name='RxRoutineCollection' AND c.record_type!=512 "
                "AND r.record_type!=512 AND substr(r.record,11,8)=?", (raw[10:18],)).fetchall()
            if owners == [(oid,)]:
                return resolve_fields(properties.get(((owner << 16) | scope, member), ()))
    return {}, ['SheetSize', 'SheetOrientation']


def resolve_fields(records):
    result, missing = {}, []
    for name in ('SheetSize', 'SheetOrientation'):
        values = [value for key, value in records if key == name]
        if len(values) == 1 and values[0] is not None:
            result[name] = values[0]
        else:
            missing.append(name)
    return result, missing
