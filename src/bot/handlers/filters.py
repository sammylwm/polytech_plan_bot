from aiogram.filters import Filter
from aiogram.types import Message

from bot.identity import account_id
from bot.preferences import preferences

LOGIN_REQUIRED = "Сначала войди через личный кабинет: отправь /start и введи логин и пароль."


class UnregisteredUser(Filter):
    async def __call__(self, message: Message) -> bool:
        if message.from_user is None:
            return False
        profile = await preferences.profile(account_id(message, message.from_user.id))
        return profile is None or not profile.token
