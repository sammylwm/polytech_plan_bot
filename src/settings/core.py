from pydantic import BaseModel, SecretStr


class RedisConfig(BaseModel):
    host: str = "redis"
    port: int = 6379
    password: SecretStr = SecretStr("")


class ApiConfig(BaseModel):
    bot_secret: SecretStr = SecretStr("")
    path: str = "http://localhost:8000"


class CoreConfig(BaseModel):
    api: ApiConfig = ApiConfig()
    redis: RedisConfig = RedisConfig()
