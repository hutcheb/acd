import pytest

from acd.l5x.fbd_graph import visible_pins


@pytest.mark.parametrize(('block', 'bits', 'names'), [
    ('PIDE', (3, 90, 129), ['PV', 'CVEU', 'AtuneOn']),
    ('TOT', (3, 30, 36), ['In', 'OldTotal', 'TargetDev2Flag']),
])
def test_wide_mask_preserves_parameter_order(block, bits, names):
    raw = bytearray(100)
    for index in bits:
        raw[33 + index // 8] |= 1 << (index % 8)
    assert visible_pins(block, raw, 96) == names
    raw[95] |= 128
    with pytest.raises(ValueError, match='pin flags'):
        visible_pins(block, raw, 96)
