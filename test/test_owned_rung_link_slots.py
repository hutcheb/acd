import struct

import pytest

import test_leading_rung_links as fixture


@pytest.mark.parametrize('damage', [None, 'cycle', 'unaligned', 'out of range', 'wrong count', 'live slot'])
def test_only_a_complete_free_chain_excludes_deleted_slots(tmp_path, monkeypatch, damage):
    write = fixture.write_links

    def allocated(path, rows, leading, truncate=False):
        write(path, rows, leading, truncate)
        data = bytearray(path.read_bytes())
        data[49] = 0x40
        # Use the alternate flag for a live edge. Its successor is also
        # established by the region map.
        data[128 + 2 * 22 + 3] = 1
        free = 128 + 22
        data[free:free] = bytes([255]) + bytes(21)
        struct.pack_into('<I', data, 4, free)
        struct.pack_into('<I', data, 8, len(data) - 1)
        if damage == 'cycle':
            struct.pack_into('<I', data, free + 1, free)
        elif damage == 'unaligned':
            struct.pack_into('<I', data, 4, free + 1)
        elif damage == 'out of range':
            struct.pack_into('<I', data, free + 1, len(data))
        elif damage == 'wrong count':
            struct.pack_into('<I', data, 24, len(rows) + 1)
        elif damage == 'live slot':
            data[free] = 0
        path.write_bytes(data)

    monkeypatch.setattr(fixture, 'write_links', allocated)
    comments = fixture.exercise(tmp_path, False)
    assert [text for _, text in comments] == (
        ['', 'First text', 'Second text', ''] if damage is None else ['', '', '', ''])


def test_alternate_live_flag_needs_the_owned_successor(tmp_path, monkeypatch):
    write = fixture.write_links

    def changed(path, rows, leading, truncate=False):
        write(path, rows, leading, truncate)
        data = bytearray(path.read_bytes())
        offset = 128 + 2 * 22
        data[offset + 3] = 1
        struct.pack_into('<I', data, offset + 18, 0xdead)
        path.write_bytes(data)

    monkeypatch.setattr(fixture, 'write_links', changed)
    assert [text for _, text in fixture.exercise(tmp_path, False)] == ['', '', 'Second text', '']
