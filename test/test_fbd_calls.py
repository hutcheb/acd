import sqlite3
import struct
import pytest

from acd.l5x.fbd_aoi import call_fields, visible_call_pins
from acd.l5x.fbd_graph import BLOCK_TYPES, FUNCTIONS, PINS


def test_function_pins_are_separate_from_stateful_blocks():
    assert 0xa6 not in BLOCK_TYPES and FUNCTIONS[0xa6] == 'BAND__F'
    assert PINS['BAND__F'] == {0: 'In1', 1: 'In2', 2: 'Out'}


def test_truncated_call_parameter_list_is_refused_before_lookup():
    raw = bytearray(136)
    raw[108:112] = bytes.fromhex('ff fe ff 0a')
    raw[112:132] = '@aabbccdd@'.encode('utf-16-le')
    struct.pack_into('<H', raw, 132, 1)
    with pytest.raises(ValueError, match='extent'):
        call_fields(None, 1, 2, raw)


def test_call_pin_requires_membership_and_known_visibility():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE comps(object_id,parent_id,comp_name,record,record_type)')
    db.executemany('INSERT INTO comps VALUES(?,?,?,?,?)', [
        (7, 1, 'RxTagCollection', b'', 256), (9, 7, 'Input', b'', 260)])
    with pytest.raises(ValueError, match='belong'):
        visible_call_pins(db, 2, [(9, 1)])
    with pytest.raises(ValueError, match='visibility'):
        visible_call_pins(db, 1, [(9, 2)])
    db.close()
