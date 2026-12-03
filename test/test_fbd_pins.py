import pytest

from acd.l5x.fbd_graph import visible_pins


def test_pin_mask_selects_source_parameters_in_order():
    raw = bytearray(96)
    raw[33] = (1 << 5) | (1 << 2)
    assert visible_pins('ADD', raw, 96) == ['SourceA', 'Dest']
    raw[33] |= 1
    with pytest.raises(ValueError, match='pin flags'):
        visible_pins('ADD', raw, 96)
    raw[33] = 0
    raw[74] = 1
    with pytest.raises(ValueError, match='pin flags'):
        visible_pins('ADD', raw, 96)
