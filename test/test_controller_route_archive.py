"""Exercise CommPath from bounded archive records through the public converter."""
import gzip
import struct
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from loguru import logger
from acd.api import ConvertAcdToL5x
from acd.l5x.export_l5x import ExportL5x
from acd.record.rx import RxGeneric
from acd.zip.write_acd import build_acd_bytes

DIRECT = "Driver\U0001f680\\192.0.2.10"
PREFIX = DIRECT + "\\Backplane\\"


def attr(key, value):
    return struct.pack("<II", key, len(value)) + value


def rx(header, attrs, tail):
    raw = bytearray(header[:82]) + b"".join(attrs) + tail
    struct.pack_into("<II", raw, 74, len(raw) - 74, len(attrs) + 1)
    return raw


def make_archive(tmp, route, placement, slots):
    src = Path(__file__).resolve().parents[1] / "resources/ACDTestsWithAOI.ACD"
    export = ExportL5x(src, str(tmp / "source"))
    try:
        files, order, footer = dict(export._raw_files), export._file_order, export._footer_unknown
        root, header = export._cur.execute(
            "SELECT object_id,record FROM comps WHERE parent_id=0 AND record_type=256").fetchone()
        coll, = export._cur.execute(
            "SELECT object_id FROM comps WHERE parent_id=? AND comp_name='RxMapDeviceCollection'", (root,)
        ).fetchone()
    finally:
        export._db.close()
    values = [attr(a.attribute_id, a.value) for a in RxGeneric.from_bytes(header).extended_records
              if a.attribute_id != 0x6A]
    path = route.encode("utf-16-le")
    terminal = struct.pack("<II", 0xff, 4)
    if placement in ("counted", "counted-excluded", "counted-invalid"):
        values.append(attr(0x6A, path if placement != "counted-invalid" else bytes([0x41])))
    elif placement == "counted-truncated":
        values.append(struct.pack("<II", 0x6A, len(path) + 32) + path)
    elif placement in ("duplicate", "conflict"):
        values.append(attr(0x6A, path if placement == "duplicate" else b"X\x00"))
        terminal = attr(0x6A, path)
    elif placement == "short-header":
        terminal = struct.pack("<I", 0x6A) + b"\x04"
    elif placement == "short-value":
        terminal = struct.pack("<II", 0x6A, len(path) + 8) + path
    elif placement == "bad-unicode":
        terminal = attr(0x6A, b"\x00\xd8")
    else:
        adjustment = 4 if placement in ("last-includes-four", "ambiguous-tail") else 0
        terminal = struct.pack("<II", 0x6A, len(path) + adjustment) + path
    if placement == "counted-excluded":
        terminal = attr(0xff, b"END!")
    controller = rx(header, values, terminal)

    packed = files["Comps.Dat"]
    compressed = packed.startswith(b"\x1f\x8b")
    dat = gzip.decompress(packed) if compressed else packed
    stop = struct.unpack_from("<I", dat, 8)[0] + 1
    pos = struct.unpack_from("<I", dat, 12)[0]
    stream = bytearray(dat[:pos])
    replaced = 0
    while pos < stop:
        ident, length = struct.unpack_from("<HI", dat, pos)
        assert length >= 6
        entry = dat[pos:pos + length]
        pos += length
        if ident == 0xfafa:
            oid, parent = struct.unpack_from("<II", entry, 22)
            if oid == root:
                envelope = bytearray(entry[6:154])
                struct.pack_into("<I", envelope, 0, len(envelope) + len(controller))
                if placement == "counted-excluded":
                    # Here the leading size field is excluded and the final
                    # four physical bytes belong to the last attribute.
                    struct.pack_into("<I", envelope, 0, len(envelope) + len(controller) - 4)
                    body = envelope + controller
                else:
                    # These four bytes belong to the outer DAT entry only.
                    body = envelope + controller + b"JUNK"
                stream += struct.pack("<HI", ident, len(body) + 6) + body
                replaced += 1
                continue
            if parent == coll:
                continue
        stream.extend(entry)
    assert replaced == 1
    for idx, slot in enumerate(slots, 1):
        name = "Local" if idx == 1 else "Other"
        metadata = bytearray(0x30)
        struct.pack_into("<I", metadata, 0x16, idx)
        struct.pack_into("<I", metadata, 0x1c, slot)
        module = bytearray(82)
        struct.pack_into("<HH", module, 10, 0x69, idx)
        content = rx(module, [attr(1, metadata)], attr(0xff, b""))
        body = bytearray(148)
        struct.pack_into("<I", body, 0, len(body) + len(content))
        struct.pack_into("<HII", body, 10, 256, 0, 0x75000000 + idx)
        struct.pack_into("<I", body, 20, coll)
        encoded = name.encode("utf-16-le")
        body[24:24 + len(encoded)] = encoded
        body.extend(content)
        stream += struct.pack("<HI", 0xfafa, len(body) + 6) + body
    struct.pack_into("<I", stream, 8, len(stream) - 1)
    files["Comps.Dat"] = gzip.compress(stream) if compressed else bytes(stream)
    path = tmp / "route.ACD"
    path.write_bytes(build_acd_bytes(files, order, footer))
    return path


@pytest.mark.parametrize("placement,route,slots,expected", [
    ("counted", DIRECT, [2], DIRECT),
    ("counted-excluded", DIRECT, [2], DIRECT),
    ("counted-invalid", DIRECT, [2], None),
    ("last", PREFIX + "12", [0], PREFIX + "12"),
    ("last-includes-four", PREFIX + "\0", [0], PREFIX + "0"),
    ("last", PREFIX, [4], PREFIX + "4"),
    ("last", PREFIX, [], None),
    ("counted", PREFIX, [0xffffffff], None),
    ("counted", PREFIX, [0, 4], None),
    ("duplicate", DIRECT, [0], None),
    ("conflict", DIRECT, [0], None),
    ("bad-unicode", DIRECT, [0], None),
    ("short-header", DIRECT, [0], None),
    ("short-value", DIRECT, [0], None),
    ("ambiguous-tail", DIRECT, [0], None),
])
def test_route_in_archive(tmp_path, placement, route, slots, expected):
    archive = make_archive(tmp_path, route, placement, slots)
    out = tmp_path / "preview.L5X"
    messages = []
    sink = logger.add(lambda message: messages.append(str(message)), level="WARNING")
    try:
        result = ConvertAcdToL5x(archive, out).extract()
    finally:
        logger.remove(sink)
    controller = ET.parse(out).find("Controller")
    assert controller.get("CommPath") == expected
    reported = any("CommPath" in msg and controller.get("Name") in msg for msg in messages)
    assert reported == (expected is None)
    if result is not None and hasattr(result, "diagnostics"):
        scoped = [d for d in result.diagnostics if d["owner"] == controller.get("Name")
                  and "CommPath" in d["reason"]]
        assert bool(scoped) == (expected is None)

def test_truncated_counted_route_identifies_controller_before_refusal(tmp_path):
    archive = make_archive(tmp_path, DIRECT, "counted-truncated", [2])
    output = tmp_path / "invalid.L5X"
    with pytest.raises(ValueError, match=r"Controller .+: truncated counted CommPath"):
        ConvertAcdToL5x(archive, output).extract()
    assert not output.exists()
