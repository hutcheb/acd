from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from acd.api import ConvertAcdToL5x
from acd.l5x import graphic_export


@pytest.mark.parametrize("unsupported", [False, True])
def test_owned_fbd_box_without_readable_text(tmp_path, monkeypatch, unsupported):
    source = Path(__file__).resolve().parents[1] / "resources/ACDTestsWithAOI.ACD"
    original = graphic_export.attach_fbd

    def alter_note_properties(cur, controller, paper):
        statement = "UPDATE comments SET record_type=999" if unsupported else "DELETE FROM comments"
        changed = cur.execute(statement + " WHERE tag_reference GLOB 'MD_*'")
        assert changed.rowcount > 0
        return original(cur, controller, paper)

    monkeypatch.setattr(graphic_export, "attach_fbd", alter_note_properties)
    dest = tmp_path / "preview.L5X"
    with pytest.warns(RuntimeWarning, match="drawing text"):
        ConvertAcdToL5x(source, dest).extract()
    path = ".//Routine[@Name='FBDRoutine']/FBDContent/Sheet"
    expected = ET.parse(source.with_suffix(".L5X")).findall(path)
    actual = ET.parse(dest).findall(path)
    assert len(actual) == len(expected)
    assert any(s.find("TextBox") is not None for s in expected)
    for native, sheet in zip(expected, actual):
        boxes = sheet.findall("TextBox")
        if unsupported:
            assert not boxes
            assert sheet.find("Attachment") is None
        else:
            assert [b.attrib for b in boxes] == [
                {key: b.get(key) for key in ("ID", "X", "Y")} for b in native.findall("TextBox")]
            assert all(b.find("Text") is None for b in boxes)
            assert [v.attrib for v in sheet.findall("Attachment")] == [
                v.attrib for v in native.findall("Attachment")]
