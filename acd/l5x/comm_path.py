"""Decode a bounded CommPath value without replacing corrupt UTF-16."""

import struct

from acd.record.rx import LegacyRxGeneric, RxGeneric


def decode_comm_path(value):
    text = bytes(value).decode('utf-16-le')
    if text.endswith('\0'):
        text = text[:-1]
    if '\0' in text:
        raise ValueError('Embedded terminator in CommPath')
    return text or None


def read_controller_record(raw, name):
    """Attribute boundaries cannot be resynchronized after a short counted value."""
    try:
        return RxGeneric.from_bytes(raw)
    except (ValueError, EOFError, struct.error) as exc:
        if len(raw) >= 82 and struct.unpack_from("<H", raw, 10)[0] == 0x8E:
            count, = struct.unpack_from("<I", raw, 78)
            offset = 82
            for _ in range(count):
                if len(raw) - offset < 4:
                    break
                key, = struct.unpack_from("<I", raw, offset)
                if len(raw) - offset < 8:
                    end = len(raw) + 1
                else:
                    size, = struct.unpack_from("<I", raw, offset + 4)
                    end = offset + 8 + size
                if end > len(raw):
                    if key == 0x6A:
                        raise ValueError(f"Controller {name}: truncated counted CommPath; "
                                         "subsequent controller fields cannot be located") from exc
                    break
                offset = end
        raise


def controller_route(record, raw):
    """Read the counted values and, on modern records, the one bounded tail."""
    values = [bytes(a.value) for a in record.extended_records if a.attribute_id == 0x6A]
    if not isinstance(record, LegacyRxGeneric):
        offset = 82 + sum(8 + a.len_value for a in record.extended_records)
        tail = raw[offset:]
        remaining = record.count_record - len(record.extended_records)
        if remaining == 1 and len(tail) < 4:
            raise ValueError("CommPath cannot be verified with an unidentified terminal attribute")
        if tail[:4] == struct.pack("<I", 0x6A):
            if remaining != 1 or len(tail) < 8 or record.len_record != len(raw) - 74:
                raise ValueError("Invalid terminal CommPath header or record extent")
            size, = struct.unpack_from("<I", tail, 4)
            value = tail[8:]
            # A short compatibility slice without a terminator can also be
            # a truncated counted route. Never complete it with trailer bytes.
            terminated_short = size == len(value) + 4 and value.endswith(bytes(2))
            if len(value) != size and not terminated_short:
                raise ValueError("Incomplete or ambiguous terminal CommPath extent")
            values.append(value)
    if len(values) > 1:
        raise ValueError("Duplicate controller CommPath attributes")
    return decode_comm_path(values[0]) if values else None


def finish_controller_route(route, cursor, controller_id):
    if not route or not route.casefold().endswith("\\backplane\\"):
        return route
    collections = cursor.execute(
        "SELECT object_id FROM comps WHERE parent_id=? AND comp_name='RxMapDeviceCollection'",
        (controller_id,),
    ).fetchall()
    if len(collections) != 1:
        raise ValueError("CommPath requires one controller module collection")
    rows = cursor.execute(
        "SELECT record FROM comps WHERE parent_id=? AND record_type=256", collections[0],
    ).fetchall()
    slots = []
    keys = set()
    for raw, in rows:
        try:
            module = RxGeneric.from_bytes(raw)
        except (EOFError, ValueError, struct.error) as exc:
            raise ValueError("Unreadable module identity for controller CommPath") from exc
        descriptors = [a for a in module.extended_records if a.attribute_id == 1]
        if not isinstance(module, LegacyRxGeneric) and module.count_record == len(module.extended_records) + 1:
            last = 82 + sum(8 + a.len_value for a in module.extended_records)
            if len(raw) < last + 4 or raw[last:last+4] == struct.pack("<I", 1):
                raise ValueError("Ambiguous module descriptor for controller CommPath")
        if (module.cip_type != 0x69 or len(descriptors) != 1
                or len(descriptors[0].value) < 0x30 or module.comment_id in keys):
            raise ValueError("Missing or ambiguous module identity for controller CommPath")
        keys.add(module.comment_id)
        metadata = descriptors[0].value
        parent, = struct.unpack_from("<I", metadata, 0x16)
        if parent == module.comment_id:
            slots.append(struct.unpack_from("<I", metadata, 0x1C)[0])
    if len(slots) != 1 or slots[0] == 0xFFFFFFFF:
        raise ValueError("CommPath requires one self-parented module with a recorded slot")
    return route + str(slots[0])
