"""Scoped FBD editor text and attachment identities for the v4/v1 layouts."""
import struct

from acd.l5x.fbd_graph import children


def sheet_text(cur, routine, sheet, nodes):
    groups = {}
    for oid, kind, rev, raw in children(cur, sheet):
        if kind in (0x83, 0x87):
            if kind in groups or rev != 0 or len(raw) != 24:
                raise ValueError('Unsupported FBD text collection')
            groups[kind] = oid
    if not groups:
        return [], []
    if set(groups) != {0x83, 0x87}:
        raise ValueError('Incomplete FBD text collections')
    boxes = {}
    for oid, kind, rev, raw in children(cur, groups[0x83]):
        if (kind,rev,len(raw)) != (0x81,4,32):
            raise ValueError('Unsupported FBD text box')
        records = cur.execute('SELECT record FROM comps WHERE object_id=? AND record_type!=512',
                              (routine,)).fetchall()
        if len(records) != 1 or len(records[0][0]) < 18:
            raise ValueError('Missing FBD text owner')
        version, scope, owner, member_kind, routine_key = struct.unpack_from('<5H', records[0][0], 8)
        if version not in (53,54) or scope not in (0x68,0x338) or member_kind != 0x6d:
            raise ValueError('Unsupported FBD text owner')
        label, x, y = struct.unpack_from('<Iii', raw, 20)
        rows = cur.execute('SELECT record_string FROM comments WHERE parent=? AND member_ref=? '
                           'AND record_type=? AND rung_content=0 AND tag_reference=?',
                           ((owner << 16) | scope, routine_key, 6 if version == 54 else 8, f'MD_{label}')).fetchall()
        if len(rows) != 1 or not isinstance(rows[0][0], str):
            raise ValueError('Missing or ambiguous FBD text payload')
        boxes[oid] = dict(object_id=oid, label=label, x=x, y=y, text=rows[0][0])
    links = []
    for _, kind, rev, raw in children(cur, groups[0x87]):
        if (kind,rev,len(raw)) != (0x88,1,32):
            raise ValueError('Unsupported FBD attachment')
        source, dest = struct.unpack_from('<II', raw, 24)
        if source not in boxes or dest not in nodes:
            raise ValueError('FBD attachment crosses its sheet')
        links.append(dict(source=source, destination=dest))
    return list(boxes.values()), links
