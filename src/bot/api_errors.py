import logging
from html import escape

from core.api import ApiError, ApiErrorCode

logger = logging.getLogger(__name__)

RETRY_LATER = "Попробуй позже."

MESSAGES: dict[ApiErrorCode, str] = {
    ApiErrorCode.NETWORK: f"Сервис Polytech Plan недоступен. {RETRY_LATER}",
    ApiErrorCode.INVALID_RESPONSE: f"Сервис вернул некорректный ответ. {RETRY_LATER}",
    ApiErrorCode.VALIDATION: "Сервис отклонил запрос: данные не прошли проверку.",
    ApiErrorCode.END_AFTER_START: "Некорректный период: дата окончания раньше даты начала.",
    ApiErrorCode.LESSON_REQUIRES_DATE: (
        f"Сервис расписания вернул некорректные данные. {RETRY_LATER}"
    ),
    ApiErrorCode.GROUP_NOT_FOUND: (
        "Группа не найдена в расписании. Проверь группу в /profile "
        "или войди заново через /login."
    ),
    ApiErrorCode.TEACHER_NOT_FOUND: (
        "Преподаватель не найден в расписании. Войди заново через /login."
    ),
    ApiErrorCode.SCHEDULE_NOT_READY: "Расписание для группы ещё не опубликовано.",
    ApiErrorCode.UPSTREAM_UNAVAILABLE: (
        f"Сервис расписания университета недоступен. {RETRY_LATER}"
    ),
    ApiErrorCode.INVALID_SCHEDULE: (
        f"Сервис расписания вернул некорректные данные. {RETRY_LATER}"
    ),
    ApiErrorCode.SUBJECT_REQUIRED: (
        "Не удалось определить предмет. По какому предмету этот дедлайн?"
    ),
    ApiErrorCode.SUBJECT_NOT_FOUND: "Предмет не найден в расписании группы.",
    ApiErrorCode.DEADLINE_NOT_FOUND: "ДЗ уже удалено или недоступно.",
    ApiErrorCode.DATE_OR_TASK_REQUIRED: (
        "Не удалось определить дату или задание. Укажи их в тексте дедлайна."
    ),
    ApiErrorCode.AI_NOT_CONFIGURED: (
        "Распознавание дедлайнов сейчас не настроено. Сообщи администратору."
    ),
    ApiErrorCode.AI_UNAVAILABLE: (
        f"Сервис распознавания дедлайнов недоступен. {RETRY_LATER}"
    ),
    ApiErrorCode.INVALID_AI_RESPONSE: (
        "Не удалось распознать дедлайн. Переформулируй текст или попробуй позже."
    ),
    ApiErrorCode.FIO_NOT_FOUND: "Фамилия не найдена. Войди заново через /login.",
    ApiErrorCode.AUTH_GROUP_NOT_FOUND: (
        "Номер группы не найден. Войди заново через /login."
    ),
    ApiErrorCode.INVALID_CREDENTIALS: "Неверный логин или пароль.",
    ApiErrorCode.LOGIN_NOT_FOUND: (
        "Ссылка для входа устарела. Отправь /login, чтобы получить новую."
    ),
    ApiErrorCode.INIT_DATA_INVALID: "Открой ссылку кнопкой из бота в своём Telegram.",
    ApiErrorCode.TOO_MANY_ATTEMPTS: (
        "Слишком много попыток. Отправь /login, чтобы получить новую ссылку."
    ),
    ApiErrorCode.LK_UNAVAILABLE: f"Личный кабинет не отвечает. {RETRY_LATER}",
    ApiErrorCode.BOT_FORBIDDEN: (
        "Бот не может связаться с сервисом входа. Сообщи администратору."
    ),
}

EXPECTED = {
    ApiErrorCode.GROUP_NOT_FOUND,
    ApiErrorCode.TEACHER_NOT_FOUND,
    ApiErrorCode.SCHEDULE_NOT_READY,
    ApiErrorCode.SUBJECT_REQUIRED,
    ApiErrorCode.SUBJECT_NOT_FOUND,
    ApiErrorCode.DEADLINE_NOT_FOUND,
    ApiErrorCode.DATE_OR_TASK_REQUIRED,
    ApiErrorCode.INVALID_CREDENTIALS,
    ApiErrorCode.LOGIN_NOT_FOUND,
    ApiErrorCode.TOO_MANY_ATTEMPTS,
}

CLARIFICATION = {
    ApiErrorCode.SUBJECT_REQUIRED,
    ApiErrorCode.SUBJECT_NOT_FOUND,
    ApiErrorCode.DATE_OR_TASK_REQUIRED,
    ApiErrorCode.INVALID_AI_RESPONSE,
}


def error_text(exc: ApiError, action: str) -> str:
    if exc.code in EXPECTED:
        logger.info("%s: %s", action, exc.code)
    else:
        logger.warning(
            "%s: API error %s (%s) %s", action, exc.code, exc.status, exc.detail
        )
    if message := MESSAGES.get(exc.code):
        return escape(message)
    if exc.status >= 500:
        return f"{escape(action)}: сервис временно недоступен. {RETRY_LATER}"
    return f"{escape(action)}. {RETRY_LATER}"
