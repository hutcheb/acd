import sqlite3
import struct
import pytest
from acd.l5x.fbd_text import sheet_text


def test_text_selector_needs_scope_routine_and_sheet_endpoints():
    db = sqlite3.connect(':memory:')
    db.executescript("CREATE TABLE comps(object_id,record_type,record);"
                     "CREATE TABLE nameless(parent_id,object_id,record);"
                     "CREATE TABLE comments(parent, member_ref, record_type, rung_content, tag_reference, record_string);")
    raw = bytearray(18)
    struct.pack_into('<5H',raw,8,53,0x68,2,0x6d,8)
    db.execute('INSERT INTO comps VALUES(1,256,?)',(raw,))
    for parent,oid,kind,rev,label,body in [
        (3,4,0x83,0,0,b''),(3,5,0x87,0,0,b''),
        (4,6,0x81,4,42,struct.pack('<ii',-12,73)),(5,7,0x88,1,0,struct.pack('<II',6,9))]:
        data = struct.pack('<4I2HI',20+len(body),0,parent,oid,kind,rev,label)+body
        db.execute('INSERT INTO nameless VALUES(?,?,?)',(parent,oid,data))
    db.executemany('INSERT INTO comments VALUES(?,?,?,?,?,?)', [
        (0x20068,8,8,0,'MD_42','multi\nline'),(0x20068,7,8,0,'MD_42','other')])
    boxes,links = sheet_text(db.cursor(),1,3,{9})
    assert boxes == [dict(object_id=6,label=42,x=-12,y=73,text='multi\nline')]
    assert links == [dict(source=6,destination=9)]
    with pytest.raises(ValueError,match='crosses'):
        sheet_text(db.cursor(),1,3,{10})
    db.execute("UPDATE comments SET record_type=9 WHERE member_ref=8")
    assert sheet_text(db.cursor(),1,3,{9}) == (boxes,links)
    db.execute("INSERT INTO comments SELECT parent,member_ref,7,rung_content,tag_reference,'conflict' FROM comments WHERE member_ref=8")
    with pytest.raises(ValueError,match='ambiguous'):
        sheet_text(db.cursor(),1,3,{9})
    issues = []
    omitted, _ = sheet_text(db.cursor(), 1, 3, {9}, issues=issues)
    assert omitted[0]['text'] is None and issues == ['Missing or ambiguous drawing text for sheet 3, label 42']
    from acd.l5x.graphic_export import append_notes
    content = []
    assert append_notes(content, {9: 0}, 1, omitted, links) == 2
    assert content == []
    db.close()


def test_graph_note_framing_preserves_each_source_line_break():
    from xml.etree import ElementTree as ET
    from acd.l5x.graphic_export import append_notes
    content = []
    ids = {10: 0}
    assert append_notes(content, ids, 1, [dict(object_id=20, label=1, x=0, y=0,
                        text='Left\r\r\nRight')], [dict(source=20, destination=10)]) == 2
    assert ET.fromstring(content[0]).findtext('Text') == '\nLeft\n\nRight\n'
    assert ET.fromstring(content[1]).attrib == {'FromID': '1', 'ToID': '0'}
