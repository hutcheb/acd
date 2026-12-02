import pytest

from acd.l5x.graphic_export import numbering_order


def test_input_ids_compare_literal_spelling_and_keep_equal_operands_in_label_order():
    nodes = [dict(kind='IRef', operand=operand, label=label) for label, operand in
             [(8, 'a'), (4, '2'), (6, 'Z'), (2, '10'), (7, 'Z')]]
    assert [n['label'] for n in numbering_order(nodes, 'IRef')] == [2, 4, 6, 7, 8]


def test_blocks_are_numbered_by_instruction_then_instance():
    nodes = [dict(kind='Block', instruction=kind, operand=operand, label=i)
             for i, (kind, operand) in enumerate([('SEL', 'A'), ('DIV', 'Z'), ('DIV', 'B')])]
    assert [n['label'] for n in numbering_order(nodes, 'Block')] == [2, 1, 0]
    nodes[0]['operand_error'] = 'Unreadable operand'
    with pytest.raises(ValueError, match='Unreadable operand'):
        numbering_order(nodes, 'Block')


def test_unverified_collation_preserves_source_order():
    nodes = [dict(kind='IRef', operand=operand, label=i) for i, operand in enumerate(['é', 'A'])]
    assert numbering_order(nodes, 'IRef') == nodes
