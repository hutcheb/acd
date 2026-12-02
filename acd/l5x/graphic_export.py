"""Write source-owned graph objects using routine-local Studio XML IDs."""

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


def fbd_xml(cursor, routine_id):
    sheets = []
    next_id = 0
    for sheet in inspect(cursor, routine_id):
        if "text_error" in sheet:
            raise ValueError(sheet["text_error"])
        ids = {}
        content = []
        for kind in ("IRef", "ORef", "Block"):
            for node in ordered([n for n in sheet["nodes"] if n["kind"] == kind]):
                if "operand_error" in node:
                    raise ValueError(node["operand_error"])
                ids[node["object_id"]] = next_id
                attrs = {"Type": node["instruction"]} if kind == "Block" else {}
                attrs.update(ID=next_id, X=node["x"], Y=node["y"], Operand=node["operand"])
                if kind == "Block":
                    attrs["VisiblePins"] = " ".join(node["visible_pins"])
                content.append(element(kind, attrs))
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

        for box in ordered(sheet["text_boxes"]):
            if box["object_id"] in ids:
                raise ValueError("Duplicate graphical object ID")
            ids[box["object_id"]] = next_id
            text = box["text"].replace("\r\n", "\n")
            content.append(element("TextBox", dict(ID=next_id, X=box["x"], Y=box["y"]),
                                   [element("Text", {}, [cdata(text)])]))
            next_id += 1
        for link in sorted(sheet["attachments"], key=lambda a: (ids[a["source"]], ids[a["destination"]])):
            content.append(element("Attachment", dict(FromID=ids[link["source"]], ToID=ids[link["destination"]])))
        sheets.append(element("Sheet", {"Number": sheet["number"]}, content or None))
    return element("FBDContent", {}, sheets)
