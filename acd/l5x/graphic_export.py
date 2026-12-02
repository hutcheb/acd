"""Write source-owned graph objects using routine-local Studio XML IDs."""
import struct

from acd.l5x.elements import _XML_ILLEGAL_RE, _escape_xml_attr
from acd.l5x.fbd_graph import inspect


def element(name, attrs, content=None):
    for value in attrs.values():
        if _XML_ILLEGAL_RE.search(str(value)):
            raise ValueError("Invalid XML character in graphical attribute")
    opening = "<" + name + "".join(
        f' {key}="{_escape_xml_attr(value)}"' for key, value in attrs.items()
    )
    if content is None:
        return opening + "/>"
    return opening + ">\n" + "\n".join(content) + "\n</" + name + ">"


def cdata(value):
    if _XML_ILLEGAL_RE.search(value):
        raise ValueError("Invalid XML character in graphical text")
    return "<![CDATA[" + value.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def ordered(items):
    if len({item["label"] for item in items}) != len(items):
        raise ValueError("Ambiguous graphical object order")
    return sorted(items, key=lambda item: item["label"])


def append_notes(content, ids, next_id, boxes, attachments, *, unsigned_y=False):
    unavailable = set()
    for box in ordered(boxes):
        if box["object_id"] in ids:
            raise ValueError("Duplicate graphical object ID")
        ids[box["object_id"]] = next_id
        y = box["y"] & 0xFFFFFFFF if unsigned_y else box["y"]
        attrs = dict(ID=next_id, X=box["x"], Y=y)
        if box["text"] is not None:
            text = box["text"].replace("\r\n", "\n").replace("\r", "\n")
            content.append(element("TextBox", attrs, [element("Text", {}, [cdata(text)])]))
        elif box.get("geometry_only"):
            content.append(element("TextBox", attrs))
        else:
            unavailable.add(box["object_id"])
        next_id += 1
    for link in sorted(attachments, key=lambda a: (ids[a["source"]], ids[a["destination"]])):
        if link["source"] in unavailable:
            continue
        content.append(element("Attachment", dict(FromID=ids[link["source"]], ToID=ids[link["destination"]])))
    return next_id


def numbering_order(nodes, kind):
    group = ordered([node for node in nodes if node["kind"] == kind])
    for node in group:
        if "operand_error" in node:
            raise ValueError(node["operand_error"])
    if kind in ("IRef", "Block") and all(node["operand"].isascii() for node in group):
        # Stable sorting preserves the source label for equal operands.
        group.sort(key=lambda node: (node.get("instruction", ""), node["operand"]))
    return group


def fbd_xml(cursor, routine_id, paper, issues):
    sheets = []
    next_id = 0
    for sheet in inspect(cursor, routine_id):
        if "text_error" in sheet:
            raise ValueError(sheet["text_error"])
        issues.extend(sheet.get("note_issues", ()))
        ids = {}
        content = []
        for kind in ("IRef", "ORef", "Block", "Function", "AddOnInstruction"):
            for node in numbering_order(sheet["nodes"], kind):
                ids[node["object_id"]] = next_id
                attrs = {"Type": node["instruction"]} if kind in ("Block", "Function") else {}
                if kind == "AddOnInstruction":
                    attrs["Name"] = node["definition"]
                attrs.update(ID=next_id, X=node["x"], Y=node["y"])
                if kind != "Function":
                    attrs["Operand"] = node["operand"]
                if kind in ("Block", "AddOnInstruction"):
                    attrs["VisiblePins"] = " ".join(node["visible_pins"])
                if 'autotune' in node:
                    attrs['AutotuneTag'] = node['autotune']
                body = ([element('Array', dict(Name='StorageArray', Operand=node['storage_array']))]
                        if 'storage_array' in node else None)
                content.append(element(kind, attrs, body))
                next_id += 1

        wires = sorted(sheet["wires"], key=lambda w: (
            ids[w["source"]], ids[w["destination"]], w["source_pin"], w["destination_pin"]))
        for wire in wires:
            attrs = {"FromID": ids[wire["source"]]}
            if "from_param" in wire:
                attrs["FromParam"] = wire["from_param"]
            attrs["ToID"] = ids[wire["destination"]]
            if "to_param" in wire:
                attrs["ToParam"] = wire["to_param"]
            content.append(element("Wire", attrs))

        next_id = append_notes(content, ids, next_id, sheet["text_boxes"], sheet["attachments"],
                               unsigned_y=True)
        sheets.append(element("Sheet", {"Number": sheet["number"]}, content or None))
    return element("FBDContent", paper, sheets)


def attach_fbd(cursor, controller, properties):
    import struct
    import warnings
    from acd.l5x.graph_paper import routine_paper

    for owner in [*controller.programs, *controller.aois]:
        for routine in owner.routines:
            if routine.type != 'FBD':
                continue
            try:
                paper, missing = routine_paper(cursor, routine._object_id, properties)
                notes = []
                routine._fbd_content = fbd_xml(cursor, routine._object_id, paper, notes)
                reason = 'description visibility, box widths and execution order are incomplete'
                if notes:
                    reason += '. ' + '. '.join(notes)
                if missing:
                    reason += '; unresolved ' + ', '.join(missing)
            except (ValueError, EOFError, struct.error) as exc:
                reason = str(exc)
            warnings.warn(f'FBD routine {routine.name} in {owner.name}: {reason}', RuntimeWarning)
