"""Bounded geometry and wire identities of the supported Nameless FBD layout."""
import re
import struct
from acd.record.rx import RxGeneric


SUPPORTED_NODES = {
    1: {0x95, 0xa6, 0xa7, 0xa9, 0xa, 0xd, 0xe, 0x13, 0x15, 0x19, 0x1b, 0x21, 0x24, 0x4c, 0x4f, 0x52, 0x55, 0x5b, 0x5d, 0x5e, 0x5f, 0x60, 0x61, 0x63},
    2: {0x8a, 0xa, 0xb, 0xd, 0xe, 0x15, 0x19, 0x21, 0x22, 0x24, 0x25, 0x26, 0x37, 0x3f, 0x48, 0x4f, 0x52, 0x55, 0x5b, 0x5e, 0x5f, 0x60, 0x61, 0x63},
}

BLOCK_TYPES = {
    0xa: 'ADD',
    0xb: 'TOT',
    0x13: 'SCL',
    0x15: 'SEL',
    0x19: 'HLL',
    0x1b: 'PIDE',
    0x21: 'BAND',
    0x22: 'BOR',
    0x24: 'BNOT',
    0x25: 'HPF',
    0x26: 'LPF',
    0x37: 'MSTD',
    0x3f: 'AND',
    0x48: 'ABS',
    0x4c: 'SIN',
    0x4f: 'DIV',
    0x52: 'MUL',
    0x55: 'SUB',
    0x5b: 'TONR',
    0x5d: 'GEQ',
    0x5e: 'GRT',
    0x5f: 'LEQ',
    0x60: 'LES',
    0x61: 'LIM',
    0x63: 'NEQ',
}
FUNCTIONS = {0x95: 'DIV__F', 0xa6: 'BAND__F', 0xa7: 'BOR__F', 0xa9: 'BNOT__F'}
NODE_CLASSES = {**dict.fromkeys(FUNCTIONS, 'Function'), 0x8a: 'AddOnInstruction', 0xd: 'ORef', 0xe: 'IRef', **dict.fromkeys(BLOCK_TYPES, 'Block')}


_ARITHMETIC = {2: 'SourceA', 3: 'SourceB', 5: 'Dest'}
_BOOLEAN = {3: 'In1', 4: 'In2', 5: 'In3', 6: 'In4', 13: 'Out'}
PINS = {
    'DIV__F': {0:'SourceA', 1:'SourceB', 2:'Dest'},
    **dict.fromkeys(('BAND__F', 'BOR__F'), {0:'In1', 1:'In2', 2:'Out'}),
    'BNOT__F': {0:'In', 1:'Out'},
    **dict.fromkeys(('ADD','AND','DIV','GEQ','MUL','NEQ','GRT','LEQ','LES','SUB'), _ARITHMETIC),
    **dict.fromkeys(('BOR','BAND'), _BOOLEAN),
    'SIN': {2:'Source', 4:'Dest'},
    'TONR': {3:'TimerEnable', 4:'PRE', 5:'Reset', 8:'ACC', 11:'DN'},
    'SCL': {1:'EnableIn', 3:'In', 4:'InRawMax', 5:'InRawMin', 6:'InEUMax',
            7:'InEUMin', 8:'Limiting', 9:'EnableOut', 11:'Out', 12:'MaxAlarm',
            13:'MinAlarm', 14:'Status', 15:'InstructFault', 16:'InRawRangeInv'},
    'ABS': {2: 'Source', 4: 'Dest'},
    'BNOT': {3: 'In', 6: 'Out'},
    'HLL': {3: 'In', 4: 'HighLimit', 5: 'LowLimit', 9: 'Out', 10: 'HighAlarm', 11: 'LowAlarm'},
    'HPF': {3: 'In', 5: 'WLead', 6: 'Order', 13: 'Out'},
    'LIM': {2: 'LowLimit', 3: 'Test', 4: 'HighLimit', 6: 'Dest'},
    'LPF': {3: 'In', 5: 'WLag', 6: 'Order', 13: 'Out'},
    'MSTD': {3: 'In', 6: 'SampleEnable', 7: 'NumberOfSamples', 11: 'Out', 12: 'Average'},
    'PIDE': {
        3: 'PV', 4: 'PVFault', 7: 'SPProg', 9: 'SPCascade', 10: 'SPHLimit',
        11: 'SPLLimit', 13: 'RatioProg', 20: 'CVProg', 26: 'CVEUMax', 27: 'CVEUMin',
        31: 'FF', 34: 'HandFB', 36: 'WindupHIn', 37: 'WindupLIn', 40: 'PGain',
        41: 'IGain', 42: 'DGain', 64: 'ProgProgReq', 65: 'ProgOperReq',
        66: 'ProgCasRatReq', 67: 'ProgAutoReq', 68: 'ProgManualReq',
        69: 'ProgOverrideReq', 70: 'ProgHandReq', 77: 'TimingMode', 79: 'RTSTime',
        80: 'RTSTimeStamp', 83: 'AtuneStart', 90: 'CVEU', 91: 'CV', 96: 'SP', 101: 'E',
        104: 'WindupHOut', 105: 'WindupLOut', 110: 'PVHHAlarm', 111: 'PVHAlarm',
        112: 'PVLAlarm', 113: 'PVLLAlarm', 114: 'PVROCPosAlarm', 115: 'PVROCNegAlarm',
        116: 'DevHHAlarm', 117: 'DevHAlarm', 118: 'DevLAlarm', 119: 'DevLLAlarm',
        120: 'ProgOper', 121: 'CasRat', 122: 'Auto', 123: 'Manual', 124: 'Override',
        125: 'Hand', 129: 'AtuneOn',
    },
    'SEL': {3: 'In1', 4: 'In2', 5: 'SelectorIn', 8: 'Out'},
    'TOT': {
        3: 'In', 5: 'TimeBase', 12: 'ProgProgReq', 13: 'ProgOperReq', 14: 'ProgStartReq',
        15: 'ProgStopReq', 16: 'ProgResetReq', 29: 'Total', 30: 'OldTotal',
        31: 'ProgOper', 32: 'RunStop', 33: 'ProgResetDone', 34: 'TargetFlag',
        35: 'TargetDev1Flag', 36: 'TargetDev2Flag',
    },
}

# Direction is part of each supported instruction's pin contract.
_OUTPUT_PINS = {
    'DIV__F': {2}, 'BAND__F': {2}, 'BOR__F': {2}, 'BNOT__F': {1},
    'ADD': {5}, 'AND': {5}, 'DIV': {5}, 'GEQ': {5}, 'MUL': {5}, 'NEQ': {5},
    'BOR': {13}, 'BAND': {13}, 'SIN': {4}, 'TONR': {8, 11},
    'SCL': {9, 11, 12, 13, 14, 15, 16},
    'ABS': {4},
    'BNOT': {6},
    'GRT': {5},
    'HLL': {9},
    'HPF': {13},
    'LEQ': {5},
    'LES': {5},
    'LIM': {6},
    'LPF': {13},
    'MSTD': {11},
    'PIDE': {90, 101, 104, 105, 129},
    'SEL': {8},
    'SUB': {5},
    'TOT': {29, 30},
}

# A visible but unwired parameter has no verified endpoint direction.
_INPUT_PINS = {name: set(pins) - _OUTPUT_PINS[name] for name, pins in PINS.items()}
_INPUT_PINS.update({
    'HLL': {3, 4, 5},
    'MSTD': {3, 6, 7},
    'PIDE': {3, 4, 7, 10, 11, 20, 26, 27, 36, 37, 40, 41, 42, 64, 67, 68},
    'TOT': {3, 5, 12, 14, 15, 16},
})


def visible_pins(instruction, raw, end):
    # The counted operand begins at end. All preceding mask bits must be known.
    mask = int.from_bytes(raw[33:end], 'little')
    pins = PINS[instruction]
    if mask & ~sum(1 << i for i in pins):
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
        if kind not in SUPPORTED_NODES.get(rev, ()) or len(raw) < 32:
            raise ValueError('Unsupported FBD node layout')
        x,y = struct.unpack_from('<ii',raw,24)
        nodes[obj] = dict(object_id=obj,kind=NODE_CLASSES[kind],x=x,y=y,
                          label=struct.unpack_from('<I', raw, 20)[0])
        if routine is not None:
            from acd.l5x.fbd_operands import operand
            try:
                if kind in FUNCTIONS:
                    if len(raw) != 32:
                        raise ValueError('Unsupported FBD function extent')
                    nodes[obj]['instruction'] = FUNCTIONS[kind]
                    continue
                if kind == 0x8a:
                    from acd.l5x.fbd_aoi import call_fields
                    nodes[obj].update(call_fields(cur, routine, obj, raw))
                    continue
                start = mask_end = {1: 96, 2: 100}[rev]
                if (rev, kind) in ((1, 0x1b), (2, 0x37)):
                    from acd.l5x.fbd_auxiliary import auxiliary_layout
                    start, mask_end, extra = auxiliary_layout(cur, routine, obj, kind, raw)
                    nodes[obj].update(extra)
                if kind in BLOCK_TYPES:
                    if (raw[start:start+4] != bytes.fromhex('ff fe ff 0a')
                            or not re.fullmatch(r'@[0-9a-fA-F]{8}@', raw[start+4:].decode('utf-16-le'))):
                        raise ValueError('Unsupported FBD instruction instance operand')
                    nodes[obj]['instruction'] = BLOCK_TYPES[kind]
                nodes[obj]['operand'] = operand(cur, routine, rev, raw, start=start)
                if kind in BLOCK_TYPES:
                    nodes[obj]['visible_pins'] = visible_pins(BLOCK_TYPES[kind], raw, mask_end)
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
            if node['kind'] == 'AddOnInstruction':
                required = 'Output' if field == 'from_param' else 'Input'
                target = node.get('call_pins', {}).get(pin)
                if target is None or target[1] != required:
                    raise ValueError('Unresolved or incorrectly directed FBD call parameter')
                wire[field] = target[0]
            elif node['kind'] in ('Function', 'Block'):
                instruction = node.get('instruction')
                if pin not in PINS.get(instruction, {}):
                    raise ValueError('Unsupported FBD block wire pin')
                directions = _OUTPUT_PINS if field == 'from_param' else _INPUT_PINS
                if pin not in directions[instruction]:
                    raise ValueError('FBD wire connects a block pin in the wrong direction')
                wire[field] = PINS[instruction][pin]
            elif pin != 0 or node['kind'] != ('IRef' if field == 'from_param' else 'ORef'):
                raise ValueError('Invalid FBD reference endpoint or pin')
        wires.append(wire)
    result = dict(number=number,nodes=list(nodes.values()),wires=wires)
    if routine is not None:
        from acd.l5x.fbd_text import sheet_text
        try:
            result['note_issues'] = []
            result['text_boxes'], result['attachments'] = sheet_text(
                cur, routine, oid, nodes, issues=result['note_issues'], retain_box_geometry=True)
        except ValueError as exc:
            result['text_error'] = str(exc)
    return result


def sheet_records(cur, routine_oid, language):
    rows = cur.execute('SELECT record FROM comps WHERE object_id=? AND record_type!=512', (routine_oid,)).fetchall()
    if len(rows)!=1:
        raise ValueError('Missing or ambiguous FBD routine')
    record = RxGeneric.from_bytes(bytes(rows[0][0]))
    sfc = language == 'SFC'
    if record.cip_type not in (0x68,0x338) or record.record_format_version not in (53,54):
        raise ValueError('Unsupported graphical routine layout')
    roots = [bytes(a.value) for a in record.extended_records if a.attribute_id==0x69]
    if len(roots)!=1 or len(roots[0])!=4:
        raise ValueError('Invalid FBD graph reference')
    root = int.from_bytes(roots[0],'little')
    owned = level(cur,[routine_oid],0x400 if sfc else 0x85,1 if sfc else 2,None)
    if len(owned)!=1 or owned[0][0]!=root:
        raise ValueError('FBD graph is not owned by this routine')
    current = [root]
    aspect = (0x3ff,1,52) if sfc else (0x84,3,56)
    for kind,rev,size in (aspect,(2,0,24),(1,0,28),(4,0,24),(3,1,48)):
        rows = level(cur,current,kind,rev,size)
        current = [oid for oid,_ in rows]
    return rows


def inspect(cur,routine_oid):
    rows = sheet_records(cur,routine_oid,'FBD')
    sheets = sorted((sheet_geometry(cur,oid,raw,routine_oid) for oid,raw in rows),key=lambda s:s['number'])
    if not sheets or len({s['number'] for s in sheets}) != len(sheets):
        raise ValueError('Missing or duplicate FBD sheet number')
    return sheets
