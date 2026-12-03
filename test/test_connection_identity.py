import sqlite3
import struct

import pytest

from acd.l5x.connection_identity import connection_indexes, resolve_terminal, terminal_reference
from acd.record.rx import RxGeneric


def record(revision, kind, address, tag_oid, fields):
    buf = bytearray(82)
    struct.pack_into('<HH', buf, 8, revision, kind)
    struct.pack_into('<I', buf, 54, address)
    struct.pack_into('<I', buf, 70, tag_oid)
    for key, value in fields:
        buf += struct.pack('<II', key, len(value)) + value
    struct.pack_into('<II', buf, 74, len(buf) - 74, len(fields))
    return buf


@pytest.mark.parametrize('bad', [None, 'duplicate address', 'other scope', 'reverse id', 'owner', 'data address'])
def test_connection_address_requires_the_reciprocal_scoped_storage(bad):
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE comps(object_id,parent_id,comp_name,record_type,record)')
    address = 0x12345678
    tag = record(63, 0x6b, address, 7, [(0x66, struct.pack('<I', 12)), (0x6b, bytes(4))])
    struct.pack_into('<I', tag, 50, 8)
    data = record(36, 0x6a, address + (bad == 'data address'), 9 if bad == 'reverse id' else 7, [])
    rows = [(4, 1, 'RxDataCollection', 256, b''), (5, 1, 'RxTagCollection', 256, b''),
            (7, 5, 'Signal', 256, tag), (8, 4, 'Storage', 256, data)]
    if bad == 'duplicate address':
        rows.append((9, 5, 'Other', 256, tag))
    if bad == 'other scope':
        rows[0] = (4, 2, 'RxDataCollection', 256, b'')
    db.executemany('INSERT INTO comps VALUES (?,?,?,?,?)', rows)
    candidates, configs = connection_indexes(db.cursor(), 1)
    core = bytearray(793)
    struct.pack_into('<H', core, 0, 5)
    struct.pack_into('<I', core, 8, address)
    assert configs.get(address) == (7 if bad in (None, 'owner') else None)
    if bad:
        with pytest.raises(ValueError, match='reciprocal'):
            resolve_terminal(candidates, 0x190, core, 13 if bad == 'owner' else 12)
    else:
        assert resolve_terminal(candidates, 0x190, core, 12) == 7
        with pytest.raises(ValueError, match='reciprocal'):
            resolve_terminal(candidates, 0x191, core, 12)
    db.close()


def test_role_header_does_not_consume_an_unavailable_reference_or_four_trailer_bytes():
    core = record(41, 0x69, 0, 0, [(1, bytes(793)), (0x191, bytes(4))])
    # Both inputs supply the same header. Only the shorter record ends at it.
    raw = core[:-4]
    struct.pack_into('<I', raw, 74, len(raw)-74)
    rx = RxGeneric.from_bytes(bytes(raw))
    assert terminal_reference(raw, rx, rx.extended_records) == 0x191
    assert terminal_reference(raw[:-1], rx, rx.extended_records) is None
    assert terminal_reference(raw + b'TAIL', rx, rx.extended_records) is None
    raw[-4:] = struct.pack('<I', 8)
    assert terminal_reference(raw, rx, rx.extended_records) is None


def test_terminal_reference_needs_both_enclosing_bounds():
    from types import SimpleNamespace
    raw = bytes(82) + struct.pack('<II', 0x13e, 4)
    for record in (SimpleNamespace(), SimpleNamespace(count_record=1), SimpleNamespace(len_record=16)):
        assert terminal_reference(raw, record, []) is None


def test_index_accepts_direct_unclaimed_configuration_storage_only():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE comps(object_id,parent_id,comp_name,record_type,record)')
    raw = record(36, 0x6a, 777, 0xffffffff, [])
    db.executemany('INSERT INTO comps VALUES(?,?,?,?,?)', [
        (3, 1, 'RxDataCollection', 256, b''), (7, 3, 'Config', 256, raw)])
    assert connection_indexes(db.cursor(), 1)[1] == {777: 7}
    db.execute("INSERT INTO comps VALUES(8,3,'Duplicate',256,?)", (raw,))
    assert connection_indexes(db.cursor(), 1)[1] == {}
    db.close()
