"""Lossless KeyValues evidence tokens and structurally located ability definitions.

This parser compares source evidence; it does not interpret inheritance, execute
scripts, or collapse duplicate keys into a dictionary.
"""


def keyvalue_tokens(text):
    """Return literal tokens, retaining order, duplicate keys and quoted escapes."""
    if not isinstance(text, str):
        raise ValueError("KeyValues source must be text")
    text = text.removeprefix("\ufeff")
    tokens, index = [], 0
    while index < len(text):
        char = text[index]
        if char.isspace():
            index += 1
        elif text.startswith("//", index):
            end = text.find("\n", index)
            index = len(text) if end < 0 else end
        elif char in "{}":
            tokens.append(char)
            index += 1
        elif char == '"':
            end = index + 1
            while end < len(text) and text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            if end >= len(text):
                raise ValueError("Unterminated KeyValues string")
            tokens.append(text[index : end + 1])
            index = end + 1
        else:
            end = index + 1
            while end < len(text) and not text[end].isspace() and text[end] not in '{}"':
                end += 1
            tokens.append(text[index:end])
            index = end
    return tokens


def ability_definition_blocks(text):
    """Return complete definition token blocks without accepting facets as abilities."""
    tokens = keyvalue_tokens(text)
    blocks = []

    def walk(index, parents, nested=False):
        while index < len(tokens):
            key = tokens[index]
            if key == "}":
                if not nested:
                    raise ValueError("Unbalanced KeyValues braces")
                return index + 1
            if key == "{" or index + 1 >= len(tokens):
                raise ValueError("KeyValues entry needs a name and value")
            value = tokens[index + 1]
            if value == "}":
                raise ValueError("KeyValues entry needs a value")
            if value != "{":
                index += 2
                continue
            name = key[1:-1] if key.startswith('"') else key
            path = (*parents, name)
            end = walk(index + 2, path, True)
            if (len(path) == 2 and path[0] == "DOTAAbilities") or (
                len(path) == 4
                and path[0] == "DOTAHeroes"
                and path[1].startswith("npc_dota_hero_")
                and path[2] == "AbilityDefinitions"
            ):
                blocks.append(
                    {
                        "name": name,
                        "owner": path[1] if len(path) == 4 else None,
                        "tokens": tokens[index + 2 : end - 1],
                    }
                )
            index = end
        if nested:
            raise ValueError("Unbalanced KeyValues braces")
        return index

    walk(0, ())
    return blocks
