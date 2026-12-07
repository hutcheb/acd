import struct
import pytest
from acd.l5x.connection_fields import connection_fields


@pytest.mark.parametrize('code, name', [(5,'Input'), (6,'Output'), (28,'SafetyInput'),
                                        (29,'SafetyOutput'), (48,'StandardDataDriven')])
def test_type_and_interval_follow_fields_instead_of_display_name(code, name):
    raw = bytearray(793)
    struct.pack_into('<HI', raw, 0, code, 83000)
    raw[323] = 1
    expected = dict(Name='Arbitrary', Type=name, RPI='83000', Unicast='false')
    if code in (28, 29):
        expected['MaxObservedNetworkDelay'] = '0'
    assert connection_fields('Arbitrary', raw) == expected
    raw[323] = 2
    assert connection_fields('Arbitrary', raw)['Unicast'] == 'true'
    raw[323] = 0
    assert 'Unicast' not in connection_fields('Arbitrary', raw)


def test_unknown_and_tag_link_descriptors_do_not_become_io_connections():
    raw = bytearray(793)
    raw[0] = 10
    assert connection_fields('Any', raw) is None
    raw[0] = 253
    with pytest.raises(ValueError, match='type'):
        connection_fields('Any', raw)
    raw[0], raw[323] = 5, 99
    with pytest.raises(ValueError, match='unicast'):
        connection_fields('Any', raw)


def test_paired_safety_connections_with_tied_source_sequence_keep_their_roles():
    from acd.l5x.connection_fields import ordered_connections
    incoming = (0, {'Type':'SafetyInput', 'Name':'Z'}, {})
    outgoing = (0, {'Type':'SafetyOutput', 'Name':'A'}, {})
    for pair in ([incoming, outgoing], [outgoing, incoming]):
        problems = []
        assert [a['Name'] for a, _ in ordered_connections(pair, 'Owner', problems)] == ['Z', 'A']
        assert not problems
    problems = []
    ordered_connections([incoming, incoming], 'Owner', problems)
    assert problems[0]['code'] == 'connection-order' and problems[0]['owner'] == 'Owner'
