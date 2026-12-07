"""Resolve bounded v63 aliases from independently owned object identities.

The compatibility reader can end inside the final text attribute. Never extend
that reader into a possible FAFA trailer. Only accept a spelling corroborated by
the target identity, element type, array bounds, and source bit displacement.
"""
import re
import struct

from acd.record.rx import RxGeneric


def fixed_alias(cursor, record, raw, declaration_id, collection_id):
    if record.record_format_version != 63 or record.cip_type != 0x6B or record.count_record != 4:
        return None
    attrs = record.extended_records
    keys = [a.attribute_id for a in attrs]
    complete = keys == [1, 0x82, 0x66, 0x65]
    if not complete and keys != [1, 0x82, 0x66]:
        return None
    if len(attrs[0].value) != 590 or len(attrs[1].value) != 4 or attrs[2].value != bytes([255]) * 4:
        return None
    length_difference = len(raw) - 74 - record.len_record
    if length_difference != 0 and not (complete and length_difference == 4):
        return None
    start = 82 + sum(8 + a.len_value for a in attrs[:3])
    if start + 8 > len(raw):
        return None
    key, size = struct.unpack_from('<II', raw, start)
    if key != 0x65 or size % 2 or start + 8 + size - len(raw) not in (0, 4):
        return None
    if complete:
        # Other fully encoded path grammars retain the existing resolver.
        token = r'@[0-9a-fA-F]{8}@'
        if not re.fullmatch(token + rf'(?:\[\d+\](?:\.\d+)?|\.{token})\x00?',
                            attrs[3].value.decode('utf-16-le')):
            return None

    oid = record.main_record.data_table_instance
    if (record.parent_id != collection_id or int.from_bytes(raw[70:74], 'little') != declaration_id
            or cursor.execute('SELECT 1 FROM ambiguous_alias_ids WHERE object_id IN (?, ?, ?)',
                              (declaration_id, collection_id, oid)).fetchone()):
        raise ValueError('Alias declaration or target identity is ambiguous or conflicts with its owner')
    rows = cursor.execute(
        'SELECT parent_id, record FROM comps WHERE object_id=? AND record_type=256', (oid,),
    ).fetchall()
    if len(rows) != 1:
        raise ValueError('Array alias has no unique live target')
    target_collection, bounded = rows[0]
    if target_collection != collection_id:
        # A complete program-scoped path may refer to a controller tag.
        # Leave that existing path intact only for the program's controller.
        if complete and cursor.execute(
            "SELECT 1 FROM comps tc JOIN comps pc ON tc.parent_id=pc.parent_id "
            "JOIN comps p ON p.parent_id=pc.object_id JOIN comps tags ON tags.parent_id=p.object_id "
            "WHERE tc.object_id=? AND tc.comp_name='RxTagCollection' "
            "AND pc.comp_name='RxProgramCollection' AND tags.object_id=? AND tags.comp_name='RxTagCollection'",
            (target_collection, collection_id),
        ).fetchone():
            return None
        raise ValueError('Alias target is outside the verified owner')
    try:
        target = RxGeneric.from_bytes(bounded)
    except (EOFError, ValueError, struct.error) as exc:
        raise ValueError('Unreadable array alias target') from exc
    if (target.record_format_version != 63 or target.cip_type != 0x6B
            or target.parent_id != collection_id or bounded[70:74] != struct.pack('<I', oid)):
        raise ValueError('Array alias target identity is unverified')
    base = target.main_record
    prefix = raw[start + 8:]
    if not (base.dimension_1 or base.dimension_2 or base.dimension_3):
        # The compatibility slice must contain all sixteen hex digits. Only
        # the token delimiter and optional terminator may be outside it.
        text = prefix.decode('utf-16-le')
        match = re.fullmatch(r'@([0-9a-fA-F]{8})@\.@([0-9a-fA-F]{8})(?:@\x00?)?', text)
        if not match or int(match[1], 16) != oid:
            raise ValueError('Scalar member alias is missing a bounded object identity')
        path = f'@{match[1]}@.@{match[2]}@'.encode('utf-16-le')
        if not any(len(encoded) == size and encoded.startswith(prefix)
                   for encoded in (path, path + b'\0\0')):
            raise ValueError('Scalar member alias extent conflicts with its tokens')
        members = cursor.execute(
            "SELECT m.object_id FROM comps m JOIN comps c ON c.object_id=m.parent_id "
            "WHERE m.object_id=? AND m.record_type=256 AND c.record_type=0 "
            "AND NOT EXISTS (SELECT 1 FROM ambiguous_alias_ids a "
            "WHERE a.object_id IN (m.object_id, c.object_id, c.parent_id)) "
            "AND c.comp_name='RxTypeMemberCollection' AND c.parent_id=?",
            (int(match[2], 16), base.data_type),
        ).fetchall()
        if len(members) != 1:
            raise ValueError('Scalar alias member is not owned by its target data type')
        return path
    if not base.cip_data_type & 0x2000 or not base.dimension_1 or base.dimension_2 or base.dimension_3:
        raise ValueError('Array alias target is not a one-dimensional array')

    offset = struct.unpack_from('<I', raw, 38)[0]
    element_type = base.cip_data_type ^ 0x2000  # remove the one-dimensional array flag
    alias_type = record.main_record.cip_data_type
    if element_type in (0xC4, 0xCA):  # DINT and REAL are 32-bit elements
        index, bit = divmod(offset, 32)
    elif offset == 0 and base.cip_data_type & 0x2000 and element_type == alias_type:
        index, bit = 0, 0  # the first element needs no assumption about UDT stride
    elif complete:
        return None  # the complete path does not require an inferred stride
    else:
        raise ValueError('Unsupported array alias element or displacement')
    if index >= base.dimension_1:
        raise ValueError('Array alias index exceeds its target dimension')
    suffix = ''
    if alias_type & 0xFF == 0xC1 and element_type == 0xC4:
        suffix = f'.{bit}'
    elif alias_type != element_type or bit:
        raise ValueError('Array alias type or bit displacement conflicts with its target')

    # Keep the source spelling of the object id, including hex letter case.
    token = prefix[:20].decode('utf-16-le')
    if len(token) != 10 or token[0] != '@' or token[-1] != '@' or token[1:-1].lower() != f'{oid:08x}':
        raise ValueError('Array alias path conflicts with its target object')
    path = f'{token}[{index}]{suffix}'.encode('utf-16-le')
    if not any(len(text) == size and text.startswith(prefix) for text in (path, path + b'\0\0')):
        raise ValueError('Array alias text conflicts with its fixed address')
    return path
