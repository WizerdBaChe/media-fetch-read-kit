"""The server may not write a sentence for a human to read.

`src/mfp/server/` is machine-read by contract and therefore English. A
`notice` is the one payload that goes straight onto a screen, so prose
written there reaches the user in the wrong language -- which it did: a bulk
removal answered with an English banner in the middle of a Chinese UI, and
nothing in 1239 tests noticed, because nothing was looking at the payload.

Translating the two offending strings would have fixed the two strings. This
looks at the SHAPE instead, so the next notice cannot be added the same way
by someone following the surrounding pattern. The renderer is
`gui/src/shared/lib/notices.ts`, which has the matching table.
"""

from __future__ import annotations

import ast
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2] / "src" / "mfp" / "server"

#: The key that carries prose. `detail` is allowed: it is a machine string
#: (an HTTP status, an exception repr) that the renderer appends after the
#: sentence it wrote itself.
PROSE_KEY = "message"


def notice_publish_calls(tree: ast.AST) -> list[ast.Call]:
    """Every `<something>.publish("notice", {...})` in this module."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        target = node.func
        if not isinstance(target, ast.Attribute) or target.attr != "publish":
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and first.value == "notice":
            found.append(node)
    return found


def prose_keys(call: ast.Call) -> list[str]:
    """Which prose keys this call's payload literal sets."""
    if len(call.args) < 2 or not isinstance(call.args[1], ast.Dict):
        # A payload built elsewhere cannot be read here. Reporting it is the
        # point: an unreadable payload must fail loudly rather than be
        # silently counted as clean.
        return ["<payload is not a literal dict>"]
    keys = []
    for key in call.args[1].keys:
        if isinstance(key, ast.Constant) and key.value == PROSE_KEY:
            keys.append(str(key.value))
    return keys


def scan() -> dict[str, list[str]]:
    offenders: dict[str, list[str]] = {}
    for path in sorted(SERVER.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for call in notice_publish_calls(tree):
            bad = prose_keys(call)
            if bad:
                offenders.setdefault(f"{path.name}:{call.lineno}", []).extend(bad)
    return offenders


def test_the_scan_finds_the_publish_calls_at_all() -> None:
    """Positive control on the finder.

    A scan that matches nothing passes for free, and this one has to survive
    people moving code between modules.
    """
    total = 0
    for path in SERVER.rglob("*.py"):
        total += len(notice_publish_calls(ast.parse(path.read_text(encoding="utf-8-sig"))))
    assert total >= 2, f"only {total} notice publishers found -- has the matcher gone stale?"


def test_the_scan_would_catch_prose_if_it_came_back() -> None:
    """Positive control on the verdict, using the payload that shipped."""
    guilty = ast.parse(
        'broadcaster.publish("notice", {"level": "info", "code": "x", '
        '"message": "removed 3 record(s)"})'
    )
    innocent = ast.parse(
        'broadcaster.publish("notice", {"level": "info", "code": "x", "removed": 3})'
    )
    assert prose_keys(notice_publish_calls(guilty)[0]) == ["message"]
    assert prose_keys(notice_publish_calls(innocent)[0]) == []


def test_a_payload_the_scan_cannot_read_is_reported_not_ignored() -> None:
    """Negative control on the escape hatch.

    The way a check like this rots is by quietly passing on the one call it
    could not parse.
    """
    opaque = ast.parse('broadcaster.publish("notice", payload)')
    assert prose_keys(notice_publish_calls(opaque)[0]) == ["<payload is not a literal dict>"]


def test_no_server_notice_carries_prose() -> None:
    offenders = scan()
    assert offenders == {}, (
        f"{offenders}\n"
        "A notice goes straight onto a screen, and this package is English by "
        "contract. Send `code` plus structured fields and add the sentence to "
        "`gui/src/shared/lib/notices.ts`, which is where the language rule "
        "lives. `detail` is available for a machine string."
    )
