from xml.etree import ElementTree

import pytest

from acd.l5x.graphic_export import append_notes


@pytest.mark.parametrize(('y', 'expected'), [(-64, '4294967232'), (0, '0'), (432, '432')])
def test_fbd_textbox_y_preserves_the_unsigned_source_word(y, expected):
    box = dict(label=1, object_id=10, x=24, y=y, text='Annotation')
    content = []
    append_notes(content, {}, 0, [box], [], unsigned_y=True)
    element = ElementTree.fromstring(content[0])
    assert element.get('Y') == expected
    assert element.get('X') == '24'

    content = []
    append_notes(content, {}, 0, [box], [])
    assert ElementTree.fromstring(content[0]).get('Y') == str(y)
