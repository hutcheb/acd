import gzip
import struct
from pathlib import Path
from xml.etree import ElementTree as ET

import warnings

import pytest

from acd.api import ConvertAcdToL5x
from acd.l5x.export_l5x import ExportL5x
from acd.zip.write_acd import build_acd_bytes


def declaration(oid, parent, name, attrs, *, dimension, cip_type, reference, displacement):
    raw = bytearray(82)
    struct.pack_into('<I', raw, 0, parent)
    struct.pack_into('<HH', raw, 8, 63, 0x6B)
    struct.pack_into('<I', raw, 26, dimension)
    struct.pack_into('<I', raw, 38, displacement)
    struct.pack_into('<I', raw, 50, reference)
    struct.pack_into('<HI', raw, 66, cip_type, 0)
    struct.pack_into('<I', raw, 70, oid)
    desc = bytearray(590)
    encoded = name.encode()
    struct.pack_into('<H', desc, 0, len(encoded))
    desc[2:2 + len(encoded)] = encoded
    entries = [(1, desc), *attrs]
    for key, value in entries:
        raw.extend(struct.pack('<II', key, len(value)) + value)
    struct.pack_into('<II', raw, 74, len(raw) - 74, len(entries))
    return raw


def frame(raw, oid, parent, name, excluded=0, trailer=b''):
    body = bytearray(148) + raw
    struct.pack_into('<I', body, 0, len(body) - excluded)
    struct.pack_into('<HHIII', body, 8, 0, 256, 0, oid, parent)
    value = name.encode('utf-16-le')
    body[24:24 + len(value)] = value
    body.extend(trailer)
    return struct.pack('<HI', 0xfafa, len(body) + 6) + body


@pytest.mark.parametrize('excluded,trailer,bit,conflict,identity', [
    (4, b'', None, False, 'valid'),
    (4, b'', 15, False, 'valid'),
    (0, b'JUNK', None, False, 'valid'),
    (0, '6\0'.encode('utf-16-le'), 15, False, 'overstated-extent'),
    (4, b'', None, True, 'valid'),
    (4, b'', None, False, 'missing'),
    (4, b'', None, False, 'foreign'),
    (4, b'', None, False, 'program-to-controller'),
    (4, b'', None, False, 'duplicate-first'),
    (4, b'', None, False, 'duplicate-last'),
])
def test_convert_addressed_array_alias(tmp_path, excluded, trailer, bit, conflict, identity):
    source = Path(__file__).resolve().parents[1] / 'resources/ACDTestsWithAOI.ACD'
    export = ExportL5x(source, str(tmp_path / 'read'))
    try:
        collection, = export._cur.execute(
            "SELECT c.object_id FROM comps c JOIN comps root ON root.object_id=c.parent_id "
            "WHERE c.comp_name='RxTagCollection' AND root.parent_id=0 AND root.record_type=256").fetchone()
        alias_owner = collection
        if identity == 'program-to-controller':
            alias_owner, = export._cur.execute(
                "SELECT t.object_id FROM comps t JOIN comps p ON p.object_id=t.parent_id "
                "JOIN comps pc ON pc.object_id=p.parent_id WHERE t.comp_name='RxTagCollection' "
                "AND pc.comp_name='RxProgramCollection' LIMIT 1").fetchone()
        files, order, footer = dict(export._raw_files), export._file_order, export._footer_unknown
    finally:
        export._db.close()
    target, alias = 0xC0DEA101, 0xC0DEA102
    base = declaration(target, collection, 'ArrayTarget', [(2, b'')], dimension=200,
                       cip_type=0x20C4, reference=0, displacement=0)
    index = 106 if conflict else 105
    selector = f'[{index}]' + ('' if bit is None else f'.{bit}')
    path = f'@{target:08X}@{selector}\0'.encode('utf-16-le')
    alias_record = declaration(
        alias, alias_owner, 'ArrayAlias', [(0x82, bytes(4)), (0x66, b'\xff' * 4), (0x65, path)],
        dimension=0, cip_type=0xC4 if bit is None else 0x7C1,
        reference=target, displacement=105 * 32 + (bit or 0))
    # In the leading-u32-excluded layout the inner Rx length can likewise
    # exclude its four-byte length field. DAT still frames every physical byte.
    struct.pack_into('<I', alias_record, 74, len(alias_record) - 74 - excluded)
    if identity == 'overstated-extent':
        # The final two claimed UTF-16 units are outside the inclusive
        # envelope. The same physical frame could instead be counted data.
        del alias_record[-4:]
        struct.pack_into('<I', alias_record, 74, len(alias_record) - 74)
    packed = files['Comps.Dat']
    compressed = packed.startswith(b'\x1f\x8b')
    plain = gzip.decompress(packed) if compressed else packed
    dat = bytearray(plain[:struct.unpack_from('<I', plain, 8)[0] + 1])
    owner = collection + 1 if identity == 'foreign' else collection
    duplicate = declaration(target, collection, 'OtherTarget', [(2, b'')], dimension=200,
                            cip_type=0x20C4, reference=0, displacement=0)
    if identity == 'duplicate-first':
        dat.extend(frame(duplicate, target, collection, 'OtherTarget'))
    if identity != 'missing':
        struct.pack_into('<I', base, 0, owner)
        dat.extend(frame(base, target, owner, 'ArrayTarget'))
    if identity == 'duplicate-last':
        dat.extend(frame(duplicate, target, collection, 'OtherTarget'))
    dat.extend(frame(alias_record, alias, alias_owner, 'ArrayAlias', excluded, trailer))
    struct.pack_into('<I', dat, 8, len(dat) - 1)
    files['Comps.Dat'] = gzip.compress(dat) if compressed else bytes(dat)
    archive = tmp_path / 'address.ACD'
    archive.write_bytes(build_acd_bytes(files, order, footer))
    if identity == 'overstated-extent':
        with_export = ExportL5x(archive, str(tmp_path / 'bounded'))
        try:
            stored, = with_export._cur.execute(
                'SELECT record FROM comps WHERE object_id=?', (alias,)).fetchone()
            assert stored == alias_record
        finally:
            with_export._db.close()
    out = tmp_path / 'preview.L5X'
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter('always')
        ConvertAcdToL5x(archive, out).extract()
    scope = './/Program' if identity == 'program-to-controller' else './Controller'
    tag = ET.parse(out).find(scope + "/Tags/Tag[@Name='ArrayAlias']")
    assert tag is not None and tag.get('TagType') == 'Alias'
    unresolved = identity in ('missing', 'foreign', 'duplicate-first', 'duplicate-last')
    if identity == 'program-to-controller':
        unresolved = True
    if conflict or unresolved:
        assert tag.get('AliasFor') is None
        assert any('Unresolved alias ArrayAlias' in str(m.message) for m in messages)
    else:
        assert tag.get('AliasFor') == 'ArrayTarget' + selector
