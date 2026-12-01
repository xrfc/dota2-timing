"""Source token comparisons must preserve the information dictionaries discard."""

import pytest

from dota_items.data.mechanics_source_blocks import ability_definition_blocks, keyvalue_tokens


def test_comments_and_spacing_are_ignored_but_literals_and_duplicates_survive():
    first = '"DOTAAbilities" { "alpha" { "x" "1" "x" "2" "text" "a // b" } }'
    second = '\ufeff // comment\n "DOTAAbilities" { "alpha" { "x" "1"\n"x" "2" "text" "a // b" } }'
    assert ability_definition_blocks(first) == ability_definition_blocks(second)
    assert ability_definition_blocks(first)[0]["tokens"][:4] == ['"x"', '"1"', '"x"', '"2"']
    assert ability_definition_blocks(first) != ability_definition_blocks(
        first.replace('"2"', '"3"')
    )


def test_only_structural_definitions_are_selected_and_duplicate_blocks_remain():
    text = """"DOTAHeroes" { "npc_dota_hero_test" {
      "Facets" { "alpha" { "x" "1" } }
      "AbilityDefinitions" { "alpha" { "nested" { "alpha" "1" } } "alpha" { "x" "2" } }
    } }"""
    blocks = ability_definition_blocks(text)
    assert len(blocks) == 2
    assert all(
        block["name"] == "alpha" and block["owner"] == "npc_dota_hero_test" for block in blocks
    )


def test_quoted_escape_spelling_and_token_order_are_not_normalized():
    assert keyvalue_tokens('"x" "a\\"b"') == ['"x"', '"a\\"b"']
    assert keyvalue_tokens('"a" "1" "b" "2"') != keyvalue_tokens('"b" "2" "a" "1"')


@pytest.mark.parametrize(
    "text", ['"x" "unfinished', '"x" {', '"x" { "v" }', '"x"', '{ "x" "1" }', '"x" "1" }']
)
def test_malformed_keyvalues_are_not_silently_compared(text):
    with pytest.raises(ValueError):
        ability_definition_blocks(text)
