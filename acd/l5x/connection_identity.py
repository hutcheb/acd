"""Resolve a modern connection's role-specific symbol address inside its controller."""
from collections import Counter, defaultdict
import struct

from acd.record.rx import RxGeneric


def terminal_reference(raw, record, fields):
    """A complete final header can identify a role even when its value is unavailable."""
    if (getattr(record, 'count_record', None) != len(fields) + 1
            or getattr(record, 'len_record', None) != len(raw) - 74):
        return None
    start = 82 + sum(8 + attr.len_value for attr in fields)
    if len(raw) != start + 8:
        return None
    key, width = struct.unpack_from('<II', raw, start)
    return key if width == 4 else None


def connection_indexes(cursor, scope):
    # The record IDs are unsigned little-endian fields. Decode them before
    # joining rather than relying on SQLite integer/BLOB coercions.
    collections = cursor.execute(
        "SELECT c.comp_name,t.object_id,t.record FROM comps c JOIN comps t ON t.parent_id=c.object_id "
        "WHERE c.parent_id=? AND c.comp_name IN ('RxTagCollection','RxDataCollection') "
        "AND c.record_type!=512 AND t.record_type!=512", (scope,))
    declarations = defaultdict(list)
    storage = defaultdict(list)
    tag_ids = Counter()
    for owner, oid, raw in collections:
        if len(raw) < 82:
            continue
        if owner == 'RxDataCollection':
            storage[oid].append(raw[:74])
        elif raw[8:12] == struct.pack('<HH', 63, 0x6b):
            tag_ids[oid] += 1
            address = struct.unpack_from('<I', raw, 54)[0]
            declarations[address].append((oid, raw))
    matches = {}
    config = {}
    by_address = defaultdict(list)
    for data_oid, candidates in storage.items():
        for data in candidates:
            if data[8:12] == struct.pack('<HH', 36, 0x6a):
                address = struct.unpack_from('<I', data, 54)[0]
                by_address[address].append(data_oid)
    for address, candidates in by_address.items():
        if address in (0, 0xffffffff) or len(candidates) != 1:
            continue
        data_oid = candidates[0]
        backing = storage[data_oid]
        if len(backing) == 1 and not declarations.get(address) and backing[0][70:74] == bytes([255]) * 4:
            config[address] = data_oid
    for address, candidates in declarations.items():
        if address in (0, 0xffffffff) or len(candidates) != 1:
            continue
        oid, raw = candidates[0]
        if tag_ids[oid] != 1:
            continue
        data_oid = struct.unpack_from('<I', raw, 50)[0]
        backing = storage.get(data_oid, ())
        if len(backing) != 1:
            continue
        data = backing[0]
        identity = struct.pack('<I', oid)
        if (data[8:12] != struct.pack('<HH', 36, 0x6a) or data[54:58] != raw[54:58]
                or data[70:74] != identity or raw[70:74] != identity):
            continue
        if by_address[address] == [data_oid]:
            config[address] = oid
        try:
            tag = RxGeneric.from_bytes(raw)
            owners = [bytes(a.value) for a in tag.extended_records if a.attribute_id == 0x66]
        except (ValueError, EOFError, struct.error):
            continue
        if len(owners) == 1 and len(owners[0]) == 4:
            matches[address] = (oid, int.from_bytes(owners[0], 'little'))
    return matches, config


def resolve_terminal(symbols, key, meta, module_oid):
    offset = {0x190: 8, 0x191: 22}[key]
    address = struct.unpack_from('<I', meta, offset)[0]
    kind = struct.unpack_from('<H', meta)[0]
    owner = 0xffffffff if kind in (10, 31) else module_oid
    match = symbols.get(address)
    if not match or match[1] != owner:
        raise ValueError('Connection endpoint has no unique reciprocal tag storage and owner')
    return match[0]
