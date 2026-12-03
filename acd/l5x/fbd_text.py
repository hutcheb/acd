"""Scoped FBD editor text and attachment identities for the v4/v1 layouts."""
import struct

from acd.l5x.fbd_graph import children


def sheet_text(cur, routine, sheet, nodes, *, issues=None, retain_box_geometry=False):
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
        roles = (7, 8, 9) if version == 53 else (6, 8, 9, 10)
        placeholders = ','.join('?' for _ in roles)
        rows = cur.execute('SELECT record_string FROM comments WHERE parent=? AND member_ref=? '
                           f'AND record_type IN ({placeholders}) AND rung_content=0 AND tag_reference=?',
                           ((owner << 16) | scope, routine_key, *roles, f'MD_{label}')).fetchall()
        text = None
        if len(rows) == 1 and isinstance(rows[0][0], str):
            text = rows[0][0]
        elif issues is None:
            raise ValueError('Missing or ambiguous FBD text payload')
        else:
            issues.append(f'Missing or ambiguous drawing text for sheet {sheet}, label {label}')
        boxes[oid] = dict(object_id=oid, label=label, x=x, y=y, text=text)
        if retain_box_geometry and not rows:
            # A live box owns its coordinates even when the text property is absent.
            # A row with an unsupported selector must remain unresolved.
            other = cur.execute(
                'SELECT 1 FROM comments WHERE parent=? AND member_ref=? AND tag_reference=? LIMIT 1',
                ((owner << 16) | scope, routine_key, f'MD_{label}')).fetchone()
            if other is None:
                boxes[oid]['geometry_only'] = True
    links = []
    for _, kind, rev, raw in children(cur, groups[0x87]):
        if (kind,rev,len(raw)) != (0x88,1,32):
            raise ValueError('Unsupported FBD attachment')
        source, dest = struct.unpack_from('<II', raw, 24)
        if source not in boxes or dest not in nodes:
            raise ValueError('FBD attachment crosses its sheet')
        links.append(dict(source=source, destination=dest))
    return list(boxes.values()), links
