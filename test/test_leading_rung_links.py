"""Regression for the outgoing link identity described by Dan Shinde in issue 71."""
import sqlite3
import struct
from contextlib import closing
from xml.etree import ElementTree as ET

import pytest

from acd.l5x.elements import RoutineBuilder
from acd.record.rung_links import supplement_rung_keys


FLAG = bytes.fromhex("000002000001")
END = 0xFFFFFFFF


def write_links(path, rows, leading, truncate=False):
    header = bytearray(128)
    header[40:52] = bytes.fromhex("81000000 1600ffff 12001000")
    struct.pack_into("<II", header, 8, 127 + 22 * len(rows), 60)
    struct.pack_into("<I", header, 24, len(rows))
    header[60:62] = header[96:98] = b"\xfe\xfe"
    struct.pack_into("<I", header, 78, 96)
    struct.pack_into("<I", header, 98, 32)
    for row in rows:
        fields = struct.pack("<IIII", *row)
        header.extend(fields + FLAG if leading else FLAG + fields)
    path.write_bytes(header[:-1] if truncate else header)


def exercise(tmp_path, leading, defect=None, last=False):
    # Both comments use object_id 1. The key belongs to the outgoing edge.
    owner = 100
    rungs = [101, 102, 103, 104]
    if defect == "overlap":
        # The first six bytes are also a possible prefix marker.
        owner = 0x100
    rows = [(200 + i, owner, prev, nxt)
            for i, (prev, nxt) in enumerate(zip([owner] + rungs, rungs + [END]))]
    if defect == "overlap":
        rows[0] = (0x20000, owner, owner, rungs[0])
    elif defect == "fork":
        rows.append((250, owner, rungs[1], rungs[3]))
    elif defect == "foreign":
        rows[2] = (202, owner + 1, rungs[1], rungs[2])
    elif defect == "wrong next":
        rows[2] = (202, owner, rungs[1], rungs[3])
    elif defect == "no tail":
        rows.pop()
    path = tmp_path / "RegnLink.Dat"
    write_links(path, rows[::-1], leading, truncate=defect == "truncated")
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE comps(comp_name,object_id,parent_id,record);
            CREATE TABLE region_map(object_id,parent_id,unknown);
            CREATE TABLE rungs(object_id,rung);
            CREATE TABLE comments(object_id,record_string,parent,record_type,rung_content,member_ref);
        """)
        body = bytearray(60)
        struct.pack_into("<H", body, 2, 77)
        struct.pack_into("<H", body, 48, 1)
        record = struct.pack("<IIHHH", 0, owner, 1, 0x6D, 5) + body
        record += struct.pack("<IIII", 12, 1, 2, 4) + bytes(4)
        db.execute("INSERT INTO comps VALUES ('Example', ?, 0, ?)", (owner, record))
        for i, oid in enumerate(rungs):
            db.execute("INSERT INTO region_map VALUES (?,?,?)", (oid, owner, i))
            db.execute("INSERT INTO rungs VALUES (?,?)", (oid, "NOP();" if not i else f"XIC(B{i})OTE(O{i});"))
        comments = [(2, "First text"), (3, "Second text")]
        if last:
            comments.append((4, "Last text"))
        for offset, text in comments:
            db.execute("INSERT INTO comments VALUES (1,?,?,1,?,?)",
                       (text, (5 << 16) | 0x6D, ((200 + offset) << 16) | 0x68, (77 << 16) | 0x6D))
        keys = {}
        supplement_rung_keys(path, db.cursor(), keys)
        output = ET.fromstring(RoutineBuilder(db.cursor(), owner, keys).build().to_xml())
        return [(r.get("Number"), (r.findtext("Comment") or "").strip("\n"))
                for r in output.findall("RLLContent/Rung")]


@pytest.mark.parametrize("leading", [False, True])
def test_scoped_comment_on_each_interior_rung(tmp_path, leading):
    assert exercise(tmp_path, leading) == [
        ("0", ""), ("1", "First text"), ("2", "Second text"), ("3", "")
    ]


def test_outgoing_tail_identifies_last_rung(tmp_path):
    assert exercise(tmp_path, True, last=True)[-1] == ("3", "Last text")


@pytest.mark.parametrize("defect", ["fork", "foreign", "wrong next", "no tail", "truncated", "overlap"])
def test_unverified_chain_never_assigns_a_comment(tmp_path, defect):
    assert exercise(tmp_path, True, defect) == [(str(i), "") for i in range(4)]
