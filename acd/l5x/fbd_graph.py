"""Bounded geometry and wire identities of the supported Nameless FBD layout."""
import re
import struct
from acd.record.rx import RxGeneric


NODE_CLASSES = {0xd: 'ORef', 0xe: 'IRef', **dict.fromkeys((0xa,0x13,0x21,0x22,0x3f,0x4c,0x4f,0x52,0x5b,0x5d,0x63),'Block')}


BLOCK_TYPES = {
    0x0a: 'ADD', 0x13: 'SCL', 0x21: 'BAND', 0x22: 'BOR', 0x3f: 'AND',
    0x4c: 'SIN', 0x4f: 'DIV', 0x52: 'MUL', 0x5b: 'TONR', 0x5d: 'GEQ', 0x63: 'NEQ',
}


_ARITHMETIC = {2: 'SourceA', 3: 'SourceB', 5: 'Dest'}
_BOOLEAN = {3: 'In1', 4: 'In2', 5: 'In3', 6: 'In4', 13: 'Out'}
PINS = {
    **dict.fromkeys(('ADD','AND','DIV','GEQ','MUL','NEQ'), _ARITHMETIC),
    **dict.fromkeys(('BOR','BAND'), _BOOLEAN),
    'SIN': {2:'Source', 4:'Dest'},
    'TONR': {3:'TimerEnable', 4:'PRE', 5:'Reset', 8:'ACC', 11:'DN'},
    'SCL': {1:'EnableIn', 3:'In', 4:'InRawMax', 5:'InRawMin', 6:'InEUMax',
            7:'InEUMin', 8:'Limiting', 9:'EnableOut', 11:'Out', 12:'MaxAlarm',
            13:'MinAlarm', 14:'Status', 15:'InstructFault', 16:'InRawRangeInv'},
}


# Direction is part of each supported instruction's pin contract.
_OUTPUT_PINS = {
    'ADD': {5}, 'AND': {5}, 'DIV': {5}, 'GEQ': {5}, 'MUL': {5}, 'NEQ': {5},
    'BOR': {13}, 'BAND': {13}, 'SIN': {4}, 'TONR': {8, 11},
    'SCL': {9, 11, 12, 13, 14, 15, 16},
}


def visible_pins(instruction, raw, end):
    # The supported records have reserved zero bytes after the low mask.
    mask = int.from_bytes(raw[33:36], 'little')
    pins = PINS[instruction]
    if any(raw[36:end]) or mask & ~sum(1 << i for i in pins):
        raise ValueError('Unsupported block pin flags')
    return [name for index, name in sorted(pins.items()) if mask & (1 << index)]


def children(cur, parent):
    result = []
    ids = set()
    for oid, raw in cur.execute('SELECT object_id,record FROM nameless WHERE parent_id=?', (parent,)):
        if len(raw) < 24 or struct.unpack_from('<III', raw, 4)[1:] != (parent, oid):
            raise ValueError('Invalid graphical record identity')
        if int.from_bytes(raw[:4], 'little') != len(raw)-4 or oid in ids:
            raise ValueError('Invalid graphical record extent or duplicate identity')
        ids.add(oid)
        kind, revision = struct.unpack_from('<HH', raw, 16)
        result.append((oid, kind, revision, raw))
    return result


def level(cur, parents, kind, version, size):
    found = []
    for parent in parents:
        for oid, cls, rev, raw in children(cur, parent):
            if cls == kind:
                if rev != version or (size is not None and len(raw) != size):
                    raise ValueError('Unsupported graphical record layout')
                found.append((oid, raw))
    return found


def sheet_geometry(cur, oid, sheet, routine=None):
    number = struct.unpack_from('<I', sheet, 40)[0]
    if not number:
        raise ValueError('Invalid FBD sheet number')
    groups = {kind: [] for kind in (7,9)}
    for group, kind, rev, raw in children(cur,oid):
        if kind not in (7, 9, 0x83, 0x87):
            raise ValueError('Unsupported FBD sheet collection type')
        if kind in groups:
            if len(raw) != 24 or rev != int(kind == 9):
                raise ValueError('Unsupported FBD sheet collection')
            groups[kind].append(group)
    if any(len(ids)!=1 for ids in groups.values()):
        raise ValueError('Missing or ambiguous FBD collection')
    nodes = {}
    for obj, kind, rev, raw in children(cur, groups[7][0]):
        supported = {1: {0xd,0xe,0xa,0x13,0x4c,0x4f,0x52,0x5b,0x5d,0x63},
                     2: {0xd,0xe,0x21,0x22,0x3f}}
        if kind not in supported.get(rev, ()) or len(raw) < 32:
            raise ValueError('Unsupported FBD node layout')
        x,y = struct.unpack_from('<ii',raw,24)
        nodes[obj] = dict(object_id=obj,kind=NODE_CLASSES[kind],x=x,y=y,
                          label=struct.unpack_from('<I', raw, 20)[0])
        if routine is not None:
            from acd.l5x.fbd_operands import operand
            try:
                if kind in BLOCK_TYPES:
                    start = {1: 96, 2: 100}[rev]
                    if (raw[start:start+4] != bytes.fromhex('ff fe ff 0a')
                            or not re.fullmatch(r'@[0-9a-fA-F]{8}@', raw[start+4:].decode('utf-16-le'))):
                        raise ValueError('Unsupported FBD instruction instance operand')
                    nodes[obj]['instruction'] = BLOCK_TYPES[kind]
                nodes[obj]['operand'] = operand(cur, routine, rev, raw)
                if kind in BLOCK_TYPES:
                    nodes[obj]['visible_pins'] = visible_pins(BLOCK_TYPES[kind], raw, start)
            except ValueError as exc:
                nodes[obj]['operand_error'] = str(exc)
    wires = []
    for _, kind, rev, raw in children(cur, groups[9][0]):
        if kind!=0x11 or rev!=7 or len(raw)!=40:
            raise ValueError('Unsupported FBD wire layout')
        source, source_pin, dest, dest_pin = struct.unpack_from('<IIII',raw,24)
        if source not in nodes or dest not in nodes:
            raise ValueError('FBD wire endpoint outside its sheet')
        wire = dict(source=source,source_pin=source_pin,destination=dest,destination_pin=dest_pin)
        for node, pin, field in [(nodes[source], source_pin, 'from_param'), (nodes[dest], dest_pin, 'to_param')]:
            if routine is None:
                continue
            if node['kind'] == 'Block':
                instruction = node.get('instruction')
                if pin not in PINS.get(instruction, {}):
                    raise ValueError('Unsupported FBD block wire pin')
                if (pin in _OUTPUT_PINS[instruction]) != (field == 'from_param'):
                    raise ValueError('FBD wire connects a block pin in the wrong direction')
                wire[field] = PINS[instruction][pin]
            elif pin != 0 or node['kind'] != ('IRef' if field == 'from_param' else 'ORef'):
                raise ValueError('Invalid FBD reference endpoint or pin')
        wires.append(wire)
    result = dict(number=number,nodes=list(nodes.values()),wires=wires)
    if routine is not None:
        from acd.l5x.fbd_text import sheet_text
        try:
            result['text_boxes'], result['attachments'] = sheet_text(cur, routine, oid, nodes)
        except ValueError as exc:
            result['text_error'] = str(exc)
    return result


def sheet_records(cur, routine_oid):
    rows = cur.execute('SELECT record FROM comps WHERE object_id=? AND record_type!=512', (routine_oid,)).fetchall()
    if len(rows)!=1:
        raise ValueError('Missing or ambiguous FBD routine')
    record = RxGeneric.from_bytes(bytes(rows[0][0]))
    if record.cip_type not in (0x68,0x338) or record.record_format_version not in (53,54):
        raise ValueError('Unsupported graphical routine layout')
    roots = [bytes(a.value) for a in record.extended_records if a.attribute_id==0x69]
    if len(roots)!=1 or len(roots[0])!=4:
        raise ValueError('Invalid FBD graph reference')
    root = int.from_bytes(roots[0],'little')
    owned = level(cur,[routine_oid],0x85,2,None)
    if len(owned)!=1 or owned[0][0]!=root:
        raise ValueError('FBD graph is not owned by this routine')
    current = [root]
    aspect = (0x84,3,56)
    for kind,rev,size in (aspect,(2,0,24),(1,0,28),(4,0,24),(3,1,48)):
        rows = level(cur,current,kind,rev,size)
        current = [oid for oid,_ in rows]
    return rows


def inspect(cur,routine_oid):
    rows = sheet_records(cur,routine_oid)
    sheets = sorted((sheet_geometry(cur,oid,raw,routine_oid) for oid,raw in rows),key=lambda s:s['number'])
    if not sheets or len({s['number'] for s in sheets}) != len(sheets):
        raise ValueError('Missing or duplicate FBD sheet number')
    return sheets
