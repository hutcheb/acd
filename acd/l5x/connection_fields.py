"""Verified fields in revision 41 of the modern connection descriptor."""
import struct
from collections import Counter
from xml.sax.saxutils import quoteattr

from acd.record.rx import RxGeneric
from acd.l5x.connection_identity import resolve_terminal, terminal_reference


CONNECTION_TYPES = {5: 'Input', 6: 'Output', 28: 'SafetyInput', 29: 'SafetyOutput', 48: 'StandardDataDriven'}
TAG_LINK_TYPES = {9, 10, 30, 31}


def descriptor(raw):
    record = RxGeneric.from_bytes(bytes(raw))
    if record.cip_type != 0x69 or record.record_format_version not in (41, 42):
        raise ValueError('Unsupported connection record revision or class')
    fields = {}
    for attr in record.extended_records:
        if attr.attribute_id in fields:
            raise ValueError('Duplicate connection attribute')
        fields[attr.attribute_id] = bytes(attr.value)
    meta = fields.get(1, b'')
    if len(meta) != {41: 793, 42: 797}[record.record_format_version]:
        raise ValueError('Unsupported connection metadata size')
    return meta, fields, terminal_reference(raw, record, record.extended_records)


def measured_network_delay(meta):
    """Observed safety transport interval, in 128-microsecond ticks."""
    if len(meta) not in (793, 797) or int.from_bytes(meta[:2], 'little') not in (28, 29, 30):
        return None
    ticks = int.from_bytes(meta[314:316], 'little')
    # The captures do not distinguish the wider encoding when the high byte is set.
    if ticks > 255:
        return None
    milliseconds, fraction = divmod(ticks * 128, 1000)
    return f'{milliseconds}.{fraction:03d}' if fraction else str(milliseconds)


def connection_fields(name, meta):
    kind = int.from_bytes(meta[:2], 'little')
    if kind in TAG_LINK_TYPES:
        return None
    if kind not in CONNECTION_TYPES:
        raise ValueError('Unsupported connection type')
    unicast = meta[323]
    if unicast not in (0, 1, 2):
        raise ValueError('Unsupported unicast setting')
    attrs = dict(Name=name, Type=CONNECTION_TYPES[kind], RPI=str(struct.unpack_from('<I', meta, 2)[0]))
    delay = measured_network_delay(meta)
    if delay is not None:
        attrs['MaxObservedNetworkDelay'] = delay
    if unicast:
        attrs['Unicast'] = 'true' if unicast == 2 else 'false'
    return attrs


def assembly_fields(metadata):
    if len(metadata) != 793 or int.from_bytes(metadata[:2], 'little') != 48:
        return {}
    fields = {name: str(struct.unpack_from('<I', metadata, offset)[0])
              for name, offset in (('InputSize', 12), ('OutputSize', 26))}
    # The verified profile carries a four-word CIP logical path to Assembly,
    # an 8-bit instance, and the two 8-bit connection points.
    path = metadata[371:379]
    if metadata[370] == 4 and path[:2] == b'\x20\x04' and path[2::2] == b'\x24\x2c\x2c':
        fields['ConnectionPath'] = path.hex(' ')
    return fields


def endpoint_suffix(tag_name, owner_oid, role):
    import re
    match = re.fullmatch(r'&([0-9a-fA-F]{8}):([IO][0-9]*)', tag_name)
    if match and int(match[1], 16) == owner_oid and match[2][0] == role[0]:
        return match[2]
    return None


def ordered_connections(entries, owner, issues):
    from itertools import groupby
    result = []
    for seq, seq_group in groupby(entries, key=lambda entry: entry[0]):
        group = list(seq_group)
        kinds = [attrs['Type'] for _, attrs, _ in group]
        if len(group) == 2 and set(kinds) == {'SafetyInput', 'SafetyOutput'}:
            group.sort(key=lambda entry: entry[1]['Type'] == 'SafetyOutput')
        elif len(group) > 1:
            issues.append(dict(code='connection-order', owner=owner, sequence=seq,
                               reason='Unverified order of connection descriptors sharing a sequence'))
        result.extend((attrs, refs) for _, attrs, refs in group)
    return result


def module_connections(cursor, oid, name, symbols):
    connections, issues, tag_links = [], [], []
    rows = cursor.execute(
        "SELECT c.object_id,c.comp_name,c.record,c.seq_number FROM comps p JOIN comps c ON c.parent_id=p.object_id "
        "WHERE p.parent_id=? AND p.comp_name='RxMapConnectionCollection' "
        "AND p.record_type!=512 AND c.record_type!=512 ORDER BY c.seq_number,c.rowid", (oid,)).fetchall()
    counts = Counter(child for child, _, _, _ in rows)
    for child, label, raw, sequence in rows:
        try:
            if counts[child] != 1:
                raise ValueError('Duplicate connection descriptor identity')
            metadata, fields, missing = descriptor(raw)
            if missing in (0x190, 0x191) and missing not in fields:
                try:
                    endpoint = resolve_terminal(symbols, missing, metadata, oid)
                    fields[missing] = struct.pack('<I', endpoint)
                except ValueError as exc:
                    issues.append(dict(code='module-connection-tag', owner=name + '/' + label,
                                       object_id=child, attribute=missing, reason=str(exc)))
            attrs = connection_fields(label, metadata)
            if attrs is None:
                kind = int.from_bytes(metadata[:2], 'little')
                link = fields.get(0x190 if kind in (9, 30) else 0x191, b'')
                if len(link) != 4:
                    raise ValueError('Invalid linked tag object ID')
                tag_links.append((int.from_bytes(link, 'little'), oid, name, metadata))
                continue
            tag_ids = {}
            for key, role in ((0x190, 'InputTag'), (0x191, 'OutputTag')):
                if key in fields:
                    if len(fields[key]) != 4:
                        raise ValueError('Invalid I/O tag reference')
                    tag_ids[role] = int.from_bytes(fields[key], 'little')
            if attrs['Type'] == 'StandardDataDriven':
                attrs.update(assembly_fields(metadata))
                for role, tag_id in tag_ids.items():
                    endpoint_rows = cursor.execute(
                        "SELECT t.comp_name FROM comps t JOIN comps tc ON tc.object_id=t.parent_id "
                        "JOIN comps mc ON mc.parent_id=tc.parent_id JOIN comps m ON m.parent_id=mc.object_id "
                        "WHERE t.object_id=? AND m.object_id=? AND tc.comp_name='RxTagCollection' "
                        "AND mc.comp_name='RxMapDeviceCollection' AND t.record_type!=512 "
                        "AND tc.record_type!=512 AND mc.record_type!=512 AND m.record_type!=512",
                        (tag_id, oid)).fetchall()
                    suffix = endpoint_suffix(endpoint_rows[0][0], oid, role) if len(endpoint_rows) == 1 else None
                    if suffix is not None:
                        attrs[role + 'Suffix'] = suffix
            connections.append((sequence, attrs, tag_ids))
            reason = 'Event attributes, safety settings and I/O payloads are not fully decoded'
        except (ValueError, EOFError, struct.error) as exc:
            reason = str(exc)
        issues.append(dict(code='module-connection', owner=name + '/' + label, object_id=child, reason=reason))
    return ordered_connections(connections, name, issues), issues, tag_links


def io_access(record):
    if record.cip_type != 0x6b or record.record_format_version != 63:
        return None
    values = [bytes(a.value) for a in record.extended_records if a.attribute_id == 1]
    if len(values) != 1 or len(values[0]) != 590:
        return None
    return {0:'Read/Write', 2:'Read Only'}.get(values[0][542])


def connections_xml(module, excluded, claims):
    parts = []
    for attrs, refs in module._source_connections:
        children = []
        for role, oid in refs.items():
            if claims[oid] == 1 and oid in excluded:
                access = excluded[oid]
                attr = f' ExternalAccess={quoteattr(access)}' if access else ''
                children.append(f'<{role}{attr}/>')
        attributes = ' '.join(f'{k}={quoteattr(v)}' for k, v in attrs.items())
        parts.append(f'<Connection {attributes}>' + ''.join(children) + '</Connection>')
    return ''.join(parts)
