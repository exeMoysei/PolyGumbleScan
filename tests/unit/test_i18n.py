"""US41: every user-facing text has a Polish version with the same placeholders and HTML tags."""

import ast
import re
from collections import Counter
from pathlib import Path
from string import Formatter

import pytest

from polybot.bot import cards, casino, handlers, i18n, wallets
from polybot.bot.keyboards import card_keyboard, filters_keyboard, language_keyboard, main_menu_keyboard
from polybot.bot.texts_pl import PL
from polybot.logic.alerts import ALERT_LABELS
from polybot.logic.scenarios import EXCEPTIONAL_SCENARIOS
from polybot.logic.wallets import LEADERBOARD_PERIODS
from tests.unit.test_cards import _payloads

BOT = Path(__file__).resolve().parents[2] / "src" / "polybot" / "bot"


def _literals() -> set[str]:
    """First arguments of tr(...) written directly in the code."""
    out: set[str] = set()
    for path in BOT.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    out.add(arg.value)
    return out


def _tables() -> set[str]:
    """Texts translated through a variable."""
    out = {handlers.HELP, wallets.FOLLOW_HELP, casino.FOLLOW_HELP, casino.NOT_CONFIGURED, "BUY", "SELL"}
    out |= {"Draw", "Not a draw", "yes", "no", "unknown", *LEADERBOARD_PERIODS}
    out |= {s.label for s in EXCEPTIONAL_SCENARIOS} | set(ALERT_LABELS.values())
    out |= {c.description for c in handlers.COMMANDS}
    for table in (cards.REASONS_EN, cards.POLICY_EN, cards.PERIOD_EN, cards.MARKET_EN, cards.ROUTE_EN):
        out |= set(table.values())
    return out | {"Win: ", "NOT "}


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_every_text_is_translated_and_no_translation_is_left_over() -> None:
    used = _literals() | _tables()
    assert len(_literals()) > 80
    assert sorted(used - PL.keys()) == []
    assert sorted(PL.keys() - used) == []


@pytest.mark.parametrize("english", sorted(PL))
def test_placeholders_and_html_match(english: str) -> None:
    polish = PL[english]
    assert _fields(english) == _fields(polish)
    tag = re.compile(r"</?[a-z]+")
    assert Counter(tag.findall(english)) == Counter(tag.findall(polish))
    commands = re.compile(r"(?<![<\w])/[a-z]+")
    assert set(commands.findall(english)) == set(commands.findall(polish))


async def test_polish_cards_have_no_english_left() -> None:
    texts = []
    with i18n.use_lang("pl"):
        for p in await _payloads():
            texts += [cards.render_card(p), cards.render_rules(p), cards.render_closed(p, ["quote_stale"])]
            texts += [b.text for row in card_keyboard(1, 1, p).inline_keyboard for b in row]
        texts += [b.text for kb in (filters_keyboard({}), main_menu_keyboard()) for r in kb.inline_keyboard for b in r]
    joined = "\n".join(texts)
    for needle in ("SYGNAŁ", "KANDYDAT", "Zakłady", "Wygrywa: ", "Wydarzenie odwołane", "Sygnał zamknięty", "Ukryj"):
        assert needle in joined, needle
    english = re.compile(r"\b(the|unknown|budget|stake|payout|cancellation|expires|Win|Signals|Reason)\b")
    assert not english.search(joined), english.search(joined)


def test_language_scope_and_defaults() -> None:
    assert i18n.tr("Saved") == "Saved"
    with i18n.use_lang("pl"):
        assert i18n.tr("Saved") == "Zapisano" and i18n.tr("not in the catalogue") == "not in the catalogue"
        with i18n.use_lang(None):
            assert i18n.tr("Saved") == "Saved"
    assert i18n.current_lang() == "en"
    assert [i18n.telegram_lang(c) for c in ("pl", "pl-PL", "uk", None)] == ["pl", "pl", "en", "en"]
    assert len(language_keyboard().inline_keyboard[0]) == 2


def test_telegram_message_limits() -> None:
    assert len(PL[handlers.HELP]) + len(handlers.ADMIN_HELP) < 4096
    with i18n.use_lang("pl"):
        assert all(3 <= len(c.description) <= 256 for c in handlers.bot_commands())
