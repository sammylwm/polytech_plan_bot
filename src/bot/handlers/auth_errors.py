from core.api import ApiError


async def clear_invalid_token(exc: ApiError) -> bool:
    return False


def invalid_token_message(exc: ApiError) -> str:
    return "Не удалось выполнить запрос. Попробуй позже."
