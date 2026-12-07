"""Partial modern linked-tag properties from reciprocal controller/module identities."""
import struct

from acd.l5x.elements import ConsumeInfo, ProduceInfo, TagBuilder


def apply_descriptor(tag, routes, producer_ref):
    if len(routes) != 1:
        raise ValueError('Missing or ambiguous linked-tag connection descriptor')
    module_oid, module_name, data = routes[0]
    if len(data) not in (793, 797):
        raise ValueError('Unsupported linked connection metadata size')
    kind = struct.unpack_from('<H', data)[0]
    if kind in (9, 30):
        if producer_ref != module_oid:
            raise ValueError('Consumed tag and connection identify different producers')
        size = struct.unpack_from('<H', data, 34)[0]
        # The length-prefixed symbol is followed by a NUL inside the descriptor.
        if not 0 < size < 287 or data[36 + size] != 0:
            raise ValueError('Invalid remote symbol extent')
        remote = data[36:36+size].decode('ascii')
        if any(ord(ch) < 32 for ch in remote):
            raise ValueError('Invalid remote symbol')
        state = {1:'false', 2:'true'}.get(data[323])
        if state is None:
            raise ValueError('Unverified consumed-tag unicast setting')
        interval = TagBuilder._format_rpi(struct.unpack_from('<I', data, 2)[0])
        instance = struct.unpack_from('<H', data, 6)[0]
        from acd.l5x.connection_fields import measured_network_delay
        tag.consume_info = ConsumeInfo(tag.name, module_name, remote, str(instance), interval, state,
                                      measured_network_delay(data))
        tag.tag_type = 'Consumed'
        return 'Consumer descriptor coverage is limited to producer, symbol, instance, RPI and unicast'
    if kind not in (10, 31) or producer_ref not in (None, 0xffffffff):
        raise ValueError('Invalid produced-tag descriptor identity')
    rp = [None] * 3
    if kind == 10:
        rp = [TagBuilder._format_rpi(x) for x in struct.unpack_from('<III', data, 774)]
    # These fields also occur in the legacy producer descriptor. Read the
    # validated modern extent and reject unknown flag encodings.
    send_event = struct.unpack_from('<I', data, 308)[0]
    count = struct.unpack_from('<H', data, 321)[0]
    unicast = data[324]
    if send_event not in (0, 1) or unicast not in (0, 1):
        raise ValueError('Unverified producer event or unicast flag')
    flags = ('false', 'true')
    tag.produce_info = ProduceInfo(tag.name, str(count) if count else None,
                                   flags[send_event], flags[unicast], *rp)
    tag.tag_type = 'Produced'
    if not count:
        return 'Producer descriptor has no verified positive consumer limit'
    return 'Producer settings outside the verified template fields are unresolved'


def source_issues(cursor, controller, roots):
    """Inspect only source objects already selected as exported ordinary tags."""
    from acd.record.rx import RxGeneric, LegacyRxGeneric
    issues = []
    routes = {}
    for module in getattr(controller, 'modules', []):
        for tag_oid, module_oid, name, meta in getattr(module, '_linked_descriptors', []):
            routes.setdefault(tag_oid, []).append((module_oid, name, meta))
    for owner in [controller] + list(controller.programs):
        for tag in owner.tags:
            oid = getattr(tag, '_source_oid', None)
            if oid is None or tag.tag_type == 'Alias' or getattr(tag, '_l5x_exclude', False):
                continue
            rows = cursor.execute('SELECT record FROM comps WHERE object_id=? AND record_type!=512', (oid,)).fetchall()
            if len(rows) != 1:
                if rows:
                    issues.append(dict(code='ambiguous-tag-metadata', object_id=oid,
                                       owner=owner.name + '/' + tag.name, reason='Several live object records'))
                continue
            row = rows[0]
            try:
                parsed = RxGeneric.from_bytes(row[0])
            except Exception as exc:
                issues.append(dict(code='unreadable-tag-metadata', object_id=oid,
                                   owner=owner.name + '/' + tag.name, reason=type(exc).__name__))
                continue
            if isinstance(parsed, LegacyRxGeneric) or parsed.cip_type != 0x6B:
                continue
            attrs = {a.attribute_id: bytes(a.value) for a in parsed.extended_records}
            if any(sum(a.attribute_id == key for a in parsed.extended_records) > 1 for key in (0x6b, 0x66)):
                issues.append(dict(code='linked-tag-configuration', object_id=oid, owner=owner.name + '/' + tag.name,
                                   reason='Duplicate link reference attributes'))
                continue
            from acd.l5x.connection_identity import terminal_reference
            has_link = len(attrs.get(0x6b, b'')) == 4
            if not has_link and getattr(parsed, 'record_format_version', None) == 63 and terminal_reference(row[0], parsed, parsed.extended_records) == 0x6b:
                has_link = True
            # A local producer can omit the remote-module reference. In this
            # two-field form require its explicit link and unique connection
            # descriptor on the controller's root module.
            local_producer = (
                has_link and getattr(parsed, 'record_format_version', None) == 63 and parsed.count_record == 2
                and set(attrs) in ({1}, {1, 0x6b}) and len(attrs[1]) == 590
                and len(routes.get(oid, [])) == 1
                and any(module._source_oid == routes[oid][0][0] and module._source_oid in roots
                        for module in controller.modules)
            )
            if has_link and (len(attrs.get(0x66, b'')) == 4 or local_producer):
                from acd.l5x.linked_tags import apply_descriptor
                try:
                    remote = None if local_producer else int.from_bytes(attrs[0x66], 'little')
                    reason = apply_descriptor(tag, routes.get(oid, []), remote)
                except (ValueError, struct.error) as exc:
                    reason = str(exc)
                issues.append(dict(code='linked-tag-configuration', object_id=oid,
                                   owner=owner.name + '/' + tag.name,
                                   reason=reason))
    return issues


def attach_connections(cursor, controller, scope):
    from collections import Counter
    from loguru import logger
    from acd.record.rx import RxGeneric
    from acd.l5x.connection_fields import module_connections, connections_xml, io_access
    from acd.l5x.connection_identity import connection_indexes

    symbols, _ = connection_indexes(cursor, scope)
    roots = set()
    owners = {}
    for module in controller.modules:
        rows = cursor.execute("SELECT record FROM comps WHERE object_id=? AND record_type!=512",
                              (module._source_oid,)).fetchall()
        if len(rows) == 1:
            try:
                record = RxGeneric.from_bytes(rows[0][0])
                meta = [a.value for a in record.extended_records if a.attribute_id == 1]
                if record.cip_type == 0x69 and len(meta) == 1 and len(meta[0]) >= 48:
                    key = record.comment_id
                    owners[key] = None if key in owners else module._source_oid
                    if int.from_bytes(meta[0][22:26], 'little') == key:
                        roots.add(module._source_oid)
            except (ValueError, EOFError, struct.error):
                pass
        module._source_connections, issues, module._linked_descriptors = module_connections(
            cursor, module._source_oid, module.name, symbols)
        for issue in issues:
            logger.warning("{}: {}", issue['owner'], issue['reason'])
    claims = Counter(oid for m in controller.modules for _, refs in m._source_connections for oid in refs.values())
    excluded = {}
    for tag in controller._internal_tags:
        oid = tag._source_oid
        if claims[oid] != 1:
            continue
        rows = cursor.execute("SELECT record FROM comps WHERE object_id=? AND record_type!=512", (oid,)).fetchall()
        if len(rows) == 1:
            try:
                excluded[oid] = io_access(RxGeneric.from_bytes(rows[0][0]))
            except (ValueError, EOFError, struct.error):
                continue
    for module in controller.modules:
        module._source_connection_xml = connections_xml(module, excluded, claims)
    for issue in source_issues(cursor, controller, roots.intersection(owners.values())):
        logger.warning("{}: {}", issue['owner'], issue['reason'])
