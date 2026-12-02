"""Resolve a revision-two call using its definition, instance and parameter IDs."""
import re
import struct

from acd.l5x.fbd_graph import children
from acd.l5x.fbd_operands import scoped_tag
from acd.record.rx import RxGeneric


def ordered_declarations(rows):
    ordered = []
    seen = set()
    scopes = set()
    for oid, raw in rows:
        raw = bytes(raw)
        # Generated editor storage is not an AOI declaration.
        # Names are resolved by the caller before this helper when available.
        if len(raw) < 18:
            raise ValueError('Truncated AOI declaration identity')
        scope, own = struct.unpack_from('<II', raw, 10)
        if own in seen:
            raise ValueError('Ambiguous AOI declaration identity')
        seen.add(own)
        scopes.add(scope)
        ordered.append((own, oid, raw))
    if len(scopes) > 1:
        raise ValueError('Mixed AOI declaration scopes')
    return [(oid, raw) for _, oid, raw in sorted(ordered)]

def declaration_metadata(record):
    if record.cip_type != 0x338 or record.record_format_version != 63:
        raise ValueError('Unsupported AOI declaration revision or class')
    fields = [bytes(a.value) for a in record.extended_records if a.attribute_id == 1]
    if len(fields) != 1 or len(fields[0]) != 590:
        raise ValueError('Missing, ambiguous or incorrectly sized AOI declaration metadata')
    return fields[0]


def visible_call_pins(cursor, definition, entries):
    pins = {}
    declarations = []
    for oid, visibility in entries:
        if visibility != 1 or oid in pins:
            raise ValueError('Unsupported visibility or duplicate FBD call parameter')
        rows = cursor.execute(
            "SELECT p.comp_name,p.record FROM comps p JOIN comps pc ON pc.object_id=p.parent_id "
            "WHERE p.object_id=? AND p.record_type=260 AND pc.comp_name='RxTagCollection' "
            "AND pc.parent_id=? AND pc.record_type!=512", (oid, definition)).fetchall()
        if len(rows) != 1:
            raise ValueError('FBD parameter does not belong to the called definition')
        name, raw = rows[0]
        flags = declaration_metadata(RxGeneric.from_bytes(raw))[526]
        usage = {4: 'Input', 8: 'Output'}.get(flags & 12)
        if not name or not usage:
            raise ValueError('Unsupported FBD call parameter direction')
        pins[oid] = (name, usage)
        declarations.append((oid, raw))
    names = [pins[oid][0] for oid, _ in ordered_declarations(declarations)]
    if len(names) != len(set(names)):
        raise ValueError('Duplicate FBD call parameter name')
    return pins, names


def call_fields(cursor, routine, oid, raw):
    if (len(raw) < 136 or any(raw[32:100]) or raw[108:112] != bytes.fromhex('ff fe ff 0a')
            or raw[-2:] != bytes(2)):
        raise ValueError('Unsupported FBD call header')
    match = re.fullmatch(r'@([0-9a-fA-F]{8})@', raw[112:132].decode('utf-16-le'))
    count, = struct.unpack_from('<H', raw, 132)
    if not match or len(raw) != 136 + 8 * count:
        raise ValueError('Invalid FBD call operand or parameter extent')
    definition, auxiliary = struct.unpack_from('<II', raw, 100)
    records = children(cursor, oid)
    if (len(records) != 1 or records[0][:3] != (auxiliary, 0x9c7, 1)
            or len(records[0][3]) != 26 or records[0][3][24:] != bytes(2)):
        raise ValueError('Unsupported FBD call auxiliary record')
    instance_name, instance, _ = scoped_tag(cursor, routine, int(match[1], 16))
    if len(instance) < 46 or struct.unpack_from('<HH', instance, 8) not in ((63, 0x68), (63, 0x6b)):
        raise ValueError('Unsupported FBD call instance declaration')
    type_id, = struct.unpack_from('<I', instance, 42)
    rows = cursor.execute(
        "SELECT d.comp_name,d.record,t.record FROM comps d "
        "JOIN comps dc ON dc.object_id=d.parent_id JOIN comps root ON root.object_id=dc.parent_id "
        "JOIN comps tc ON tc.parent_id=root.object_id JOIN comps t ON t.parent_id=tc.object_id "
        "WHERE root.record_type=256 AND root.parent_id=0 AND dc.comp_name='RxUDIDefinitionCollection' "
        "AND tc.comp_name='RxDataTypeCollection' AND d.object_id=? AND t.object_id=? "
        "AND d.comp_name=t.comp_name AND d.record_type!=512 AND t.record_type!=512 "
        "AND dc.record_type!=512 AND tc.record_type!=512", (definition, type_id)).fetchall()
    if (len(rows) != 1 or rows[0][1][8:12] != struct.pack('<HH', 21, 0x338)
            or rows[0][2][8:12] != struct.pack('<HH', 171, 0x6c)):
        raise ValueError('FBD call definition and instance type do not agree')
    pins, names = visible_call_pins(cursor, definition, struct.iter_unpack('<II', raw[134:-2]))
    return dict(definition=rows[0][0], operand=instance_name, visible_pins=names, call_pins=pins)
