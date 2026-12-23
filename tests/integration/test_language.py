"""Bot language end to end: real updates through the dispatcher, stored language, alerts in each chat's language."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, SendMessage, SetMyCommands
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy import select

from polybot.bot.handlers import BotContext, build_dispatcher
from polybot.bot.i18n import localized, tr
from polybot.bot.keyboards import LangCb
from polybot.data import repo, wallets_repo
from polybot.data.tables import Outbox, Subscription
from polybot.logic.alerts import AlertType
from polybot.settings import Settings

NOW = datetime(2026, 12, 23, 18, 0, tzinfo=UTC)


class RecordingSession(BaseSession):
    """Telegram API stand-in: records every method the bot calls."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[Any] = []

    async def make_request(self, bot, method, timeout=None):  # type: ignore[no-untyped-def]  # noqa: ASYNC109
        self.calls.append(method)
        if isinstance(method, SendMessage):
            return Message(message_id=len(self.calls), date=NOW, chat=Chat(id=int(method.chat_id), type="private"))
        return True

    async def stream_content(self, *a: Any, **k: Any):  # type: ignore[no-untyped-def]
        yield b""

    async def close(self) -> None:
        return None

    def texts(self) -> list[str]:
        return [m.text for m in self.calls if isinstance(m, SendMessage)]


def text_update(uid: int, text: str, code: str) -> Update:
    user = User(id=uid, is_bot=False, first_name="T", language_code=code)
    msg = Message(message_id=1, date=NOW, chat=Chat(id=uid, type="private"), from_user=user, text=text)
    return Update(update_id=1, message=msg)


async def test_language_follows_telegram_then_the_users_choice(sessions) -> None:  # type: ignore[no-untyped-def]
    session = RecordingSession()
    bot = Bot("123456:" + "A" * 35, session=session)
    ctx = BotContext(Settings(odds_api_key=None), sessions)  # type: ignore[call-arg]
    dp = _dispatcher(ctx)
    try:
        await dp.feed_update(bot, text_update(1, "/start", "pl"))
        await dp.feed_update(bot, text_update(2, "/start", "de"))
        assert "Subskrypcja aktywna" in session.texts()[0] and "Subscription active" in session.texts()[1]

        await dp.feed_update(bot, text_update(1, "/language en", "pl"))  # the choice beats the Telegram language
        await dp.feed_update(bot, text_update(1, "/budget", "pl"))
        assert session.texts()[-1].startswith("Current budget")

        user = User(id=2, is_bot=False, first_name="T")
        card = Message(message_id=5, date=NOW, chat=Chat(id=2, type="private"), text="x")
        press = CallbackQuery(id="1", from_user=user, chat_instance="c", message=card, data=LangCb(lang="pl").pack())
        await dp.feed_update(bot, Update(update_id=2, callback_query=press))
        assert session.texts()[-1] == "Bot mówi teraz po polsku."
        assert any(isinstance(m, AnswerCallbackQuery) for m in session.calls)
        menu = [m for m in session.calls if isinstance(m, SetMyCommands)][-1]
        assert menu.commands[0].description == "Aktywne sygnały"
    finally:
        _release(dp)
    async with sessions() as s:
        langs = dict((await s.execute(select(Subscription.chat_id, Subscription.language))).all())
    assert langs == {1: "en", 2: "pl"}


async def test_queued_alert_is_written_in_each_chats_language(sessions) -> None:  # type: ignore[no-untyped-def]
    async with sessions() as s, s.begin():
        subs = [
            await repo.ensure_subscription(s, 1, 1, Decimal(100)),
            await repo.ensure_subscription(s, 2, 2, Decimal(100), "pl"),
        ]
        await s.flush()
        text = localized(tr, "Removed.")
        assert await wallets_repo.send_alert(s, subs, "whale", AlertType.WHALES, text, "k", NOW, None) == 2
    async with sessions() as s:
        rows = dict((await s.execute(select(Outbox.chat_id, Outbox.text))).all())
    assert rows == {1: "Removed.", 2: "Usunięto."}


def _dispatcher(ctx: BotContext):  # type: ignore[no-untyped-def]
    from polybot.bot.casino import router as casino_router
    from polybot.bot.handlers import router
    from polybot.bot.history import router as history_router
    from polybot.bot.premium import router as premium_router
    from polybot.bot.wallets import router as wallets_router

    for r in (router, wallets_router, casino_router, history_router, premium_router):
        r._parent_router = None  # routers are module-level and may be attached by another test
    return build_dispatcher(ctx)


def _release(dp) -> None:  # type: ignore[no-untyped-def]
    for r in list(dp.sub_routers):
        r._parent_router = None
