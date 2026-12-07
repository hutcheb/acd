import gzip
from pathlib import Path
import struct
import warnings
from xml.etree import ElementTree as ET

import pytest

from acd.api import ConvertAcdToL5x
from acd.l5x.export_l5x import ExportL5x
from acd.zip.write_acd import build_acd_bytes
from test_fixed_array_alias import declaration, frame


@pytest.mark.parametrize('displacement,expected', [(99, 'Backing.3'), (105, None)])
def test_program_bit_alias_uses_target_displacement(tmp_path, displacement, expected):
    base = Path(__file__).resolve().parents[1] / 'resources/ACDTestsWithAOI.ACD'
    export = ExportL5x(base, str(tmp_path / 'extract'))
    try:
        tags, = export._cur.execute(
            "SELECT t.object_id FROM comps t JOIN comps c ON t.parent_id=c.object_id "
            "WHERE t.comp_name='RxTagCollection' AND c.parent_id=0 AND c.record_type=256").fetchone()
        program, = export._cur.execute(
            "SELECT t.object_id FROM comps t JOIN comps p ON t.parent_id=p.object_id "
            "JOIN comps pc ON p.parent_id=pc.object_id WHERE t.comp_name='RxTagCollection' "
            "AND pc.comp_name='RxProgramCollection' LIMIT 1").fetchone()
        files, order, footer = dict(export._raw_files), export._file_order, export._footer_unknown
    finally:
        export._db.close()
    target, alias = 0xc0deab01, 0xc0deab02
    b = declaration(target, tags, 'Backing', [], dimension=0, cip_type=0xc2,
                    reference=0, displacement=96)
    a = declaration(alias, program, 'BitAlias', [(101, (f'@{target:08x}@.3\0').encode('utf-16-le'))],
                    dimension=0, cip_type=0x3c1, reference=target, displacement=displacement)
    struct.pack_into('<H', a, 10, 0x68)
    struct.pack_into('<I', a, 74, len(a) - 78)
    packed = files['Comps.Dat']
    compressed = packed.startswith(b'\x1f\x8b')
    raw = gzip.decompress(packed) if compressed else packed
    dat = bytearray(raw[:struct.unpack_from('<I', raw, 8)[0] + 1])
    dat.extend(frame(b, target, tags, 'Backing'))
    dat.extend(frame(a, alias, program, 'BitAlias', excluded=4))
    struct.pack_into('<I', dat, 8, len(dat) - 1)
    files['Comps.Dat'] = gzip.compress(dat) if compressed else bytes(dat)
    acd, out = tmp_path/'input.ACD', tmp_path/'preview.L5X'
    acd.write_bytes(build_acd_bytes(files, order, footer))
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter('always')
        ConvertAcdToL5x(acd, out).extract()
    tag = ET.parse(out).find(".//Program/Tags/Tag[@Name='BitAlias']")
    assert tag.get('TagType') == 'Alias' and tag.get('AliasFor') == expected
    assert any('Unresolved alias BitAlias' in str(m.message) for m in messages) == (expected is None)
