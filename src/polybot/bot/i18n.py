"""Bot language (US41 #55): English source texts and their Polish translation.

``tr("English text {x}", x=...)`` returns the text in the current language. The language is a context variable: the
middleware sets it for every update, ``localized`` sets it for texts built outside a handler (queued alerts). English
is the key, so a text without a translation is still readable; ``tests/unit/test_i18n.py`` fails when one is missing.
Admin commands (/pending, /stats, /pause, ...) stay in English.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery, TelegramObject

from polybot.bot.texts_pl import PL
from polybot.data.tables import Subscription

if TYPE_CHECKING:
    from polybot.bot.handlers import BotContext

LANGUAGES = {"en": "🇬🇧 English", "pl": "🇵🇱 Polski"}
DEFAULT_LANG = "en"
_lang: ContextVar[str] = ContextVar("polybot_lang", default=DEFAULT_LANG)


def current_lang() -> str:
    return _lang.get()


def set_lang(lang: str) -> None:
    """Switch the rest of the current update to another language (after the user has changed it)."""
    _lang.set(lang if lang in LANGUAGES else DEFAULT_LANG)


@contextmanager
def use_lang(lang: str | None) -> Iterator[None]:
    token = _lang.set(lang if lang in LANGUAGES else DEFAULT_LANG)
    try:
        yield
    finally:
        _lang.reset(token)


def tr(text: str, **values: object) -> str:
    template = PL.get(text, text) if _lang.get() == "pl" else text
    return template.format(**values) if values else template


def localized(render: Callable[..., str], *args: Any) -> Callable[[str], str]:
    """``render(*args)`` as a function of the language, for alerts sent to chats with different languages."""

    def in_language(lang: str) -> str:
        with use_lang(lang):
            return render(*args)

    return in_language


def telegram_lang(code: str | None) -> str:
    """Language for a new user, from the language of their Telegram app."""
    return "pl" if (code or "").lower().startswith("pl") else DEFAULT_LANG


class LanguageMiddleware(BaseMiddleware):
    """Runs every handler in the language of the chat (new chats: the language of the Telegram app)."""

    def __init__(self, ctx: BotContext) -> None:
        self.ctx = ctx

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        chat_id: int | None = None
        if isinstance(event, Message):
            chat_id = event.chat.id
        elif isinstance(event, CallbackQuery) and event.message is not None:
            chat_id = event.message.chat.id
        elif isinstance(event, PreCheckoutQuery):
            chat_id = event.from_user.id
        lang = None
        if chat_id is not None:
            async with self.ctx.sessions() as s:
                sub = await s.get(Subscription, chat_id)
                lang = sub.language if sub is not None else None
        with use_lang(lang or telegram_lang(user.language_code if user else None)):
            return await handler(event, data)
