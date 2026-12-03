import sqlite3
import struct
import pytest

from acd.l5x.fbd_auxiliary import auxiliary_layout


def test_auxiliary_pointer_locates_operand_only_within_owned_block():
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE nameless(parent_id,object_id,record)')
    text = bytes.fromhex('fffeff00fffeff0b') + 'AutotuneTag'.encode('utf-16-le')
    child = struct.pack('<4I2HI', 20 + len(text), 0, 42, 13, 0x80, 1, 0xffffffff) + text
    db.execute('INSERT INTO nameless VALUES(?,?,?)', (42, 13, child))
    for pos in (96, 100):
        raw = bytearray(pos) + struct.pack('<I', 13) + bytes.fromhex('fffeff0a')
        assert auxiliary_layout(db, 1, 42, 0x1b, raw) == (pos + 4, pos, {})
        struct.pack_into('<I', raw, pos, 14)
        with pytest.raises(ValueError, match='pointer'):
            auxiliary_layout(db, 1, 42, 0x1b, raw)
    db.close()
