"""Structured Text routines must reach the object model and the L5X export.

ACDTestsFilledRedundant.ACD carries one ST routine (STRoutine, six lines)
alongside RLL, FBD, and SFC routines. CuteLogix.ACD is ladder only and
must not gain ST content.
"""

import os
import xml.etree.ElementTree as ET

from acd.api import load_acd
from acd.l5x.elements import Routine

RESOURCES = os.path.join(os.path.dirname(__file__), "..", "resources")


def _routines(project):
    controller = project.controller
    routines = [r for p in controller.programs for r in p.routines]
    routines += [r for a in controller.aois for r in a.routines]
    return routines


def test_st_routine_source_attached_to_model():
    project = load_acd(os.path.join(RESOURCES, "ACDTestsFilledRedundant.ACD"))
    st = [r for r in _routines(project) if r.type == "ST"]
    assert len(st) == 1
    assert st[0].name == "STRoutine"
    assert len(st[0].st_lines) == 6
    assert st[0].st_lines[0].startswith("DINT := DINT AND UDINT;")


def test_st_routine_serialised_as_stcontent():
    project = load_acd(os.path.join(RESOURCES, "ACDTestsFilledRedundant.ACD"))
    xml = project.to_xml()
    root = ET.fromstring(xml)
    routine = root.find(".//Routine[@Name='STRoutine']")
    assert routine is not None
    assert routine.get("Type") == "ST"
    lines = routine.findall("./STContent/Line")
    assert len(lines) == 6
    assert [line.get("Number") for line in lines] == [str(i) for i in range(6)]
    assert lines[0].text.startswith("DINT := DINT AND UDINT;")


def test_ladder_only_project_has_no_st_content():
    project = load_acd(os.path.join(RESOURCES, "CuteLogix.ACD"))
    assert all(not r.st_lines for r in _routines(project))
    assert "<STContent>" not in project.to_xml()


def test_st_cdata_terminator_is_escaped():
    routine = Routine(
        "R", "R", "ST", [], st_lines=["x := a ]]> b;"], _object_id=1
    )
    root = ET.fromstring(routine.to_xml())
    line = root.find("./STContent/Line")
    assert line.text == "x := a ]]> b;"
