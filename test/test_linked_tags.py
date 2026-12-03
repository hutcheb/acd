import struct
from types import SimpleNamespace
import pytest
from acd.l5x.linked_tags import apply_descriptor


@pytest.mark.parametrize('size', [793, 797])
def test_consumer_requires_reciprocal_identity_and_preserves_remote_symbol(size):
    data = bytearray(size)
    struct.pack_into('<HI', data, 0, 9, 12345)
    struct.pack_into('<H', data, 34, 6)
    data[36:42] = b'Remote'
    data[323] = 2
    tag = SimpleNamespace(name='Different',tag_type='Base')
    routes = [(17,'Producer',data)]
    for invalid, producer in [(routes,18), (routes+routes,17)]:
        with pytest.raises(ValueError):
            apply_descriptor(tag, invalid, producer)
        assert tag.tag_type == 'Base'
    struct.pack_into('<H', data, 6, 513)
    apply_descriptor(tag, routes,17)
    assert tag.tag_type == 'Consumed'
    assert tag.consume_info.producer == 'Producer' and tag.consume_info.remote_tag == 'Remote'
    assert tag.consume_info.rpi == '12.345' and tag.consume_info.remote_instance == '513'


def test_producer_rpi_fields_require_supported_kind():
    data = bytearray(793)
    data[0] = 10
    struct.pack_into('<III',data,774,200,4567000,3000)
    tag = SimpleNamespace(name='Tag')
    apply_descriptor(tag,[(17,'CPU',data)],0xffffffff)
    assert tag.tag_type == 'Produced' and tag.produce_info.produce_count is None
    assert (tag.produce_info.minimum_rpi,tag.produce_info.maximum_rpi,tag.produce_info.default_rpi)==('0.200','4567','3')
    data[0] = 31
    apply_descriptor(tag,[(17,'CPU',data)],0xffffffff)
    assert tag.produce_info.minimum_rpi is None


@pytest.mark.parametrize('kind,event,unicast', [(10, 0, 1), (31, 1, 0)])
def test_producer_options_use_the_bounded_descriptor(kind, event, unicast):
    data = bytearray(793)
    struct.pack_into('<H', data, 0, kind)
    struct.pack_into('<I', data, 308, event)
    struct.pack_into('<H', data, 321, 7)
    data[324] = unicast
    tag = SimpleNamespace(name='Produced')
    apply_descriptor(tag, [(2, 'Local', data)], 0xffffffff)
    info = tag.produce_info
    assert info.produce_count == '7'
    assert info.programmatically_send_event_trigger == str(bool(event)).lower()
    assert info.unicast_permitted == str(bool(unicast)).lower()


@pytest.mark.parametrize('offset', [308, 324])
def test_unrecognized_producer_flags_are_diagnosed(offset):
    data = bytearray(793)
    data[0] = 10
    data[offset] = 2
    with pytest.raises(ValueError, match='flag'):
        apply_descriptor(SimpleNamespace(name='Produced'), [(2, 'Local', data)], 0xffffffff)
