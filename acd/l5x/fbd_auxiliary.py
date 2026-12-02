"""Bounded auxiliary operands for PIDE and MSTD graphical blocks."""
import re
import struct

from acd.l5x.fbd_graph import children
from acd.l5x.fbd_operands import scoped_tag


def counted_text(raw, offset):
    if raw[offset:offset + 3] != b'\xff\xfe\xff' or offset+4 > len(raw):
        raise ValueError('Missing FBD auxiliary counted string')
    count = raw[offset+3]
    end = offset + 4 + 2 * count
    if count == 255 or end > len(raw):
        raise ValueError('Truncated FBD auxiliary string')
    return raw[offset+4:end].decode('utf-16-le'), end


def auxiliary_layout(cursor, routine, oid, kind, raw):
    items = children(cursor, oid)
    if len(items) != 1:
        raise ValueError('Missing or ambiguous FBD auxiliary record')
    child, role, version, data = items[0]
    is_array = kind == 0x37
    if (role, version) != ((0x77, 0) if is_array else (0x80, 1)):
        raise ValueError('Unsupported FBD auxiliary record')
    # The pointer must own the exact child and immediately precede the operand.
    matches = [p for p in (96, 100) if raw[p:p+4] == struct.pack('<I', child)
               and raw[p+4:p+8] == b'\xff\xfe\xff\x0a']
    if len(matches) != 1:
        raise ValueError('FBD auxiliary pointer does not identify its operand boundary')
    pos, = matches
    start = 24
    if is_array:
        leaves = children(cursor, child)
        if len(data) != 24 or len(leaves) != 1 or leaves[0][1:3] != (0x75, 0):
            raise ValueError('Unsupported FBD array collection')
        data = leaves[0][3]
        if data[24:32] != struct.pack('<II', 8, 0xca):
            raise ValueError('Unsupported FBD array declaration')
        start = 32
    token, end = counted_text(data, start)
    key, end = counted_text(data, end)
    if end != len(data) or key != ('StorageArray' if is_array else 'AutotuneTag'):
        raise ValueError('Invalid FBD auxiliary operand role')
    fields = {}
    if token or is_array:
        match = re.fullmatch(r'@([0-9a-fA-F]{8})@', token)
        if match is None:
            raise ValueError('Unsupported FBD auxiliary tag reference')
        name, declaration, _ = scoped_tag(cursor, routine, int(match[1], 16))
        if not name or len(declaration) < 74:
            raise ValueError('Unresolved FBD auxiliary tag')
        if is_array:
            if (not int.from_bytes(declaration[26:30], 'little') or any(declaration[30:38])
                    or int.from_bytes(declaration[66:68], 'little') != 0x20ca):
                raise ValueError('Incompatible FBD storage array type')
            fields['storage_array'] = name
        else:
            fields['autotune'] = name
    return pos + 4, pos, fields
