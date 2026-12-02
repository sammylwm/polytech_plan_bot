from bot.preferences import preferences
from core.api import ApiError, request_identity


async def clear_invalid_token(exc: ApiError) -> bool:
    if exc.status != 401:
        return False
    identity = request_identity.get()
    if identity is not None:
        await preferences.clear_token(*identity)
    return True


def invalid_token_message(exc: ApiError) -> str:
    return (
        exc.detail
        or "Токен личного кабинета недействителен. Подключите аккаунт заново."
    ) + " Отправь /start, чтобы войти заново."
