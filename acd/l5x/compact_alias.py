"""Resolve two-attribute v63 aliases without extending the compatibility reader."""
import re
import struct

from acd.record.rx import RxGeneric


def member_bit(cursor, type_id, name, index, bit_offset):
    rows = cursor.execute(
        "SELECT record FROM comps WHERE object_id=? AND record_type!=512 "
        "AND NOT EXISTS (SELECT 1 FROM ambiguous_operand_ids WHERE object_id=?)",
        (type_id, type_id)).fetchall()
    if len(rows) != 1 or rows[0][0][8:12] != struct.pack('<HH', 171, 0x6c):
        raise ValueError('Unknown alias member storage layout')
    layout = RxGeneric.from_bytes(rows[0][0])
    candidates = []
    for a in layout.extended_records:
        b = a.value
        if a.attribute_id < 0x6e or len(b) != 168:
            continue
        label = b[:80].decode('utf-16-le').split('\0', 1)[0]
        if label == name:
            candidates.append(b)
    if len(candidates) != 1:
        raise ValueError('Missing or ambiguous named member storage')
    definition = candidates[0]
    count, offset = struct.unpack_from('<II', definition, 0x5c)
    width = {0xc2: 8, 0xc3: 16, 0xc4: 32, 0xc5: 64}.get(struct.unpack_from('<I', definition, 0x78)[0])
    if not width or index >= count:
        raise ValueError('Invalid member array index or element type')
    bit = bit_offset - offset * 8 - index * width
    if not 0 <= bit < width:
        raise ValueError('Alias bit outside its array element')
    return bit


def operand(cursor, rx, raw, declaration_id, collection):
    if (rx.record_format_version != 63 or rx.cip_type not in (0x68, 0x6b)
            or rx.count_record != 2):
        return None
    attrs = rx.extended_records
    keys = [a.attribute_id for a in attrs]
    if keys not in ([1], [1, 0x65]) or attrs[0].len_value != 590:
        return None
    header = 82 + 8 + attrs[0].len_value
    if len(raw) < header + 8:
        return None
    key, size = struct.unpack_from('<II', raw, header)
    if key != 0x65:
        return None
    start = header + 8
    if (size % 2 or len(raw) - 74 - rx.len_record not in (0, 4)
            or start + size - len(raw) not in (0, 4)):
        raise ValueError('Unsupported alias operand extent')
    prefix = raw[start:].decode('utf-16-le')
    token = re.match(r'@([0-9a-fA-F]{8})@\.', prefix)
    if not token:
        return None
    target_id = int(token[1], 16)
    if (rx.parent_id != collection or int.from_bytes(raw[70:74], 'little') != declaration_id
            or rx.main_record.data_table_instance != target_id):
        raise ValueError('Alias operand and declaration identify different objects')
    rows = cursor.execute(
        "SELECT t.comp_name,t.record,c.object_id,c.parent_id FROM comps t JOIN comps c ON c.object_id=t.parent_id "
        "WHERE t.object_id=? AND t.record_type IN (256,257,1280,1281) "
        "AND c.comp_name='RxTagCollection' AND c.record_type!=512", (target_id,)).fetchall()
    if len(rows) != 1:
        raise ValueError('Missing or ambiguous alias target declaration')
    name, target, target_collection, controller = rows[0]
    if target_collection != collection:
        owners = cursor.execute(
            "SELECT pc.parent_id FROM comps tags JOIN comps p ON p.object_id=tags.parent_id "
            "JOIN comps pc ON pc.object_id=p.parent_id WHERE tags.object_id=? AND tags.comp_name='RxTagCollection' "
            "AND pc.comp_name='RxProgramCollection' AND tags.record_type!=512 AND p.record_type!=512 "
            "AND pc.record_type!=512 AND NOT EXISTS (SELECT 1 FROM ambiguous_ancestry_ids "
            "WHERE object_id IN (tags.object_id,p.object_id,pc.object_id)) "
            "AND NOT EXISTS (SELECT 1 FROM ambiguous_operand_ids WHERE object_id IN (tags.object_id,pc.object_id))",
            (collection,)).fetchall()
        if owners != [(controller,)]:
            raise ValueError('Alias target is outside its controller')
    if cursor.execute('SELECT 1 FROM ambiguous_operand_ids WHERE object_id IN (?,?,?,?)',
                      (declaration_id, target_id, collection, target_collection)).fetchone():
        raise ValueError('Ambiguous alias identity')
    if (len(target) < 82 or target[8:12] != struct.pack('<HH', 63, 0x6b)
            or int.from_bytes(target[70:74], 'little') != target_id):
        raise ValueError('Unsupported alias target identity')
    target_rx = RxGeneric.from_bytes(target)
    if name.startswith('&'):
        address = re.fullmatch(r'&([0-9a-fA-F]{8})(:(?:[0-9]+:)?[IO])', name)
        if not address:
            raise ValueError('Unsupported module tag operand')
        module = int(address[1], 16)
        rows = cursor.execute(
            "SELECT m.comp_name,m.record FROM comps m JOIN comps c ON c.object_id=m.parent_id "
            "WHERE m.object_id=? AND c.parent_id=? AND c.comp_name='RxMapDeviceCollection' "
            "AND m.record_type!=512 AND c.record_type!=512", (module, controller)).fetchall()
        if (len(rows) != 1 or not rows[0][0] or rows[0][0].startswith('$')
                or len(rows[0][1]) < 12 or struct.unpack_from('<HH', rows[0][1], 8)
                not in ((166, 0x69), (169, 0x69), (174, 0x69))
                or cursor.execute('SELECT 1 FROM ambiguous_operand_ids WHERE object_id=?', (module,)).fetchone()):
            raise ValueError('Missing or ambiguous module for alias operand')
        name = rows[0][0] + address[2]
    suffix = prefix[token.end():]
    member = re.fullmatch(r'@([0-9a-fA-F]{8})(?:@\x00?)?', suffix)
    indexed = re.fullmatch(r'@([0-9a-fA-F]{8})@\[(\d+)\]\.\d*\x00?', suffix)
    if member or indexed:
        member = member or indexed
        oid = int(member[1], 16)
        rows = cursor.execute(
            "SELECT m.comp_name FROM comps m JOIN comps c ON c.object_id=m.parent_id "
            "WHERE m.object_id=? AND m.record_type=256 AND c.comp_name='RxTypeMemberCollection' "
            "AND c.record_type=0 AND c.parent_id=? AND NOT EXISTS "
            "(SELECT 1 FROM ambiguous_operand_ids WHERE object_id IN (m.object_id,c.object_id,c.parent_id))",
            (oid, target_rx.main_record.data_type)).fetchall()
        if len(rows) != 1:
            raise ValueError('Alias member has no unique definition on its target type')
        spelling, field = '@' + member[1] + '@', rows[0][0]
        if indexed:
            if rx.main_record.cip_data_type & 0xff != 0xc1:
                raise ValueError('Array bit alias does not declare BOOL')
            displacement = int.from_bytes(raw[38:42], 'little') - int.from_bytes(target[38:42], 'little')
            bit = member_bit(cursor, target_rx.main_record.data_type, field, int(indexed[2]), displacement)
            selector = f'[{indexed[2]}].{bit}'
            spelling += selector
            field += selector
    elif re.fullmatch(r'\d*\x00?', suffix):
        width = {0xc2: 8, 0xc3: 16, 0xc4: 32, 0xc5: 64}.get(target_rx.main_record.cip_data_type)
        bit = int.from_bytes(raw[38:42], 'little') - int.from_bytes(target[38:42], 'little')
        if width is None or rx.main_record.cip_data_type & 0xff != 0xc1 or not 0 <= bit < width:
            raise ValueError('Unsupported bit displacement on alias operand')
        spelling = field = str(bit)
    else:
        return None
    path = prefix[:token.end()] + spelling
    if not any(len(text.encode('utf-16-le')) == size and text.startswith(prefix) for text in (path, path + '\0')):
        raise ValueError('Alias text conflicts with its bounded identity or displacement')
    return name + '.' + field
