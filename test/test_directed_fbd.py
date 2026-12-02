from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from acd.api import ConvertAcdToL5x


def test_bundled_sheet_order_and_directed_wire_endpoints(tmp_path):
    fixture = Path(__file__).resolve().parents[1] / 'resources' / 'ACDTestsWithAOI.ACD'
    preview = tmp_path / 'fbd.L5X'
    with pytest.warns(RuntimeWarning, match='FBD routine FBDRoutine'):
        ConvertAcdToL5x(fixture, preview).extract()
    path = ".//Program[@Name='MainProgram']/Routines/Routine[@Name='FBDRoutine']/FBDContent/Sheet"
    chart = path.removesuffix('/Sheet')
    assert ET.parse(preview).find(chart).attrib == ET.parse(fixture.with_suffix('.L5X')).find(chart).attrib
    expected = ET.parse(fixture.with_suffix('.L5X')).findall(path)
    actual = ET.parse(preview).findall(path)
    assert len(actual) == len(expected) > 0
    assert sum(len(sheet.findall('Wire')) for sheet in actual) == 8
    for left, right in zip(actual, expected):
        assert left.attrib == right.attrib
        assert [n.tag for n in left] == [n.tag for n in right]
        for node, reference in zip(left, right):
            assert node.attrib == {k: v for k, v in reference.attrib.items() if k not in ('HideDesc', 'Width')}
            if node.tag == 'TextBox':
                assert node.findtext('Text') == reference.findtext('Text')
