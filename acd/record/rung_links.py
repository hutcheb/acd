"""Read the fixed-width RegnLink rows used for rung comment identities."""
import struct
from collections import defaultdict

from loguru import logger


_FLAG = bytes.fromhex("000002000001")
_END = 0xFFFFFFFF


def _leading_keys(rows, cursor, owners):
    """Verify the reported lead-ID-first frame against independent region order."""
    order = defaultdict(list)
    for owner, oid, position in cursor.execute(
        "SELECT rm.parent_id, rm.object_id, rm.unknown FROM region_map rm "
        "JOIN rungs r ON r.object_id=rm.object_id ORDER BY rm.parent_id, rm.unknown"
    ):
        order[owner].append((position, oid))

    grouped = defaultdict(list)
    for identity, owner, previous, following, _ in struct.iter_unpack("<IIII6s", rows):
        grouped[owner].append((previous, following, identity & 0xFFFF))

    keys = {}
    for owner, links in grouped.items():
        ordered = order.get(owner)
        if not ordered:
            continue
        positions, rungs = zip(*ordered)
        if (len(set(positions)) != len(positions) or len(set(rungs)) != len(rungs)
                or owner in rungs or _END in rungs or owner == _END
                or any(owners.get(oid) != owner for oid in rungs)):
            continue
        # One head, all owned neighbours, and the tail. A missing or duplicate
        # edge cannot supply evidence about the rest of this routine.
        expected = set(zip((owner,) + rungs, rungs + (_END,)))
        if len(links) != len(expected) or {(p, n) for p, n, _ in links} != expected:
            logger.warning("Incomplete or conflicting lead-first RegnLink chain for {}", owner)
            continue
        keys.update((p, key) for p, _, key in links if p != owner)
    return keys


def supplement_rung_keys(path, cursor, keys):
    """Use a scoped link only where the AST supplied no identity for that object."""
    if not path.is_file():
        return
    raw = path.read_bytes()
    if len(raw) < 52 or raw[40:52] != bytes.fromhex('81000000 1600ffff 12001000'):
        logger.warning("Unrecognized RegnLink layout; skipping supplemental rung keys")
        return
    end, pointer = struct.unpack_from('<II', raw, 8)
    end += 1  # The header stores the last used byte, before page padding.
    count = struct.unpack_from('<I', raw, 24)[0]
    if end > len(raw) or pointer + 22 > end or raw[pointer:pointer + 2] != b'\xfe\xfe':
        logger.warning("Invalid RegnLink pointer region")
        return
    region = struct.unpack_from('<I', raw, pointer + 18)[0]
    if region + 18 > end or raw[region:region + 2] != b'\xfe\xfe':
        logger.warning("Invalid RegnLink record region")
        return
    size = struct.unpack_from('<I', raw, region + 2)[0]
    start = region + size
    if size < 18 or start + count * 22 != end:
        logger.warning("Invalid RegnLink record extent")
        return

    owners = dict(cursor.execute(
        "SELECT rm.object_id, MIN(rm.parent_id) FROM region_map rm "
        "JOIN rungs ON rungs.object_id=rm.object_id GROUP BY rm.object_id "
        "HAVING MIN(rm.parent_id)=MAX(rm.parent_id)"
    ))
    rows = memoryview(raw)[start:end]
    if count and all(flag == _FLAG for _, flag in struct.iter_unpack("<16s6s", rows)):
        # A prefix marker in this candidate table leaves framing unresolved.
        if any(flag == _FLAG for flag, _ in struct.iter_unpack("<6s16s", rows)):
            logger.warning("Ambiguous RegnLink framing; skipping supplemental rung keys")
            return
        for oid, key in _leading_keys(rows, cursor, owners).items():
            keys.setdefault(oid, key)
        return
    links = {}
    for flag, identity, owner, oid, _ in struct.iter_unpack('<6sIIII', rows):
        if flag != _FLAG or owners.get(oid) != owner or oid in keys:
            continue
        key = identity & 0xffff
        links[oid] = None if oid in links and links[oid] != key else key
    keys.update(links)
