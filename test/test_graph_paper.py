import struct
from types import SimpleNamespace

from acd.l5x.graph_paper import paper_record, resolve_fields


def property_record(code=5):
    field = 'SHEETSIZE\0'.encode('utf-16-le')
    payload = struct.pack('<HHIII', 0x6d, 77, 0, 0xdd6220b4, 0x2400)
    tail = bytes([0xc4]) + bytes(13) + struct.pack('<I', code)
    part = struct.pack('<HHHI', 0, 10, len(tail), 0x20068) + payload + field + tail
    raw = struct.pack('<I', len(part)) + part
    return SimpleNamespace(identifier=0xfafa, len_record=len(raw)+6,
                           record=SimpleNamespace(record_buffer=raw))


def test_typed_setting_is_owned_and_unverified_lengths_or_codes_are_omitted():
    rec = property_record()
    assert paper_record(rec) == ((0x20068, 77), 'SheetSize', 'C - 17 x 22 in')
    assert paper_record(property_record(17))[-1] is None
    rec.record.record_buffer = rec.record.record_buffer[:-1]
    assert paper_record(rec)[-1] is None


def test_duplicate_sizes_do_not_conflict_with_an_independent_orientation():
    settings = [('SheetSize', 'B - 11 x 17 in'), ('SheetSize', 'C - 17 x 22 in'),
                ('SheetOrientation', 'Landscape')]
    assert resolve_fields(settings) == resolve_fields(settings[::-1]) == (
        {'SheetOrientation': 'Landscape'}, ['SheetSize'])


def test_label_collection_with_inherited_key_is_distinct_from_a_duplicate_routine():
    import sqlite3
    from contextlib import closing
    from acd.l5x.graph_paper import routine_paper
    with closing(sqlite3.connect(':memory:')) as db:
        cur = db.cursor()
        cur.execute('CREATE TABLE comps(object_id, parent_id, comp_name, record_type, record)')
        header = bytes(8) + struct.pack('<5H', 54, 0x68, 2, 0x6d, 77)
        rows = [(1, 0, 'RxRoutineCollection', 0, b''), (2, 1, 'Chart', 256, header),
                (3, 2, 'RxLabelCollection', 0, header)]
        cur.executemany('INSERT INTO comps VALUES (?,?,?,?,?)', rows)
        fields = {(0x20068, 77): [('SheetOrientation', 'Landscape')]}
        assert routine_paper(cur, 2, fields) == ({'SheetOrientation': 'Landscape'}, ['SheetSize'])
        cur.execute('INSERT INTO comps VALUES (?,?,?,?,?)', (4, 1, 'Second', 256, header))
        assert routine_paper(cur, 2, fields) == ({}, ['SheetSize', 'SheetOrientation'])


def test_ordinary_annotation_is_not_a_typed_drawing_property():


    text = b'operator text\0'
    field = 'SHEETSIZE\0'.encode('utf-16-le')
    body = struct.pack('<HHIII', 0x6d, 77, 0, 0x1234, 1) + field + text
    inner = struct.pack('<HHHI', 0, 10, len(text), 0x20068) + body
    raw = struct.pack('<I', len(inner)) + inner
    record = SimpleNamespace(identifier=0xfafa, len_record=len(raw)+6,
                             record=SimpleNamespace(record_buffer=raw))
    assert paper_record(record) is None
