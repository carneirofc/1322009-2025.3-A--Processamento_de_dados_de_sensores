"""Configuração centralizada lida a partir de variáveis de ambiente.

Usa ``pydantic-settings`` com prefixo ``GH_`` e delimitador ``__`` para grupos
aninhados. Exemplos::

    GH_MQTT__HOST=localhost
    GH_INFLUX__BUCKET=estufa
    GH_SIM__SEED=42

Assim, o mesmo arquivo ``.env`` configura tanto o ``docker-compose`` quanto os
serviços Python.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class MqttSettings(BaseModel):
    """Conexão com o broker MQTT (Mosquitto)."""

    host: str = "localhost"
    port: int = 1883
    keepalive: int = 60
    # Tópico assinado pelo preprocessor; o '+' casa qualquer device_id.
    raw_topic: str = "greenhouse/+/raw"
    # Tópico (wildcard) assinado pelo actuator; o '+' casa qualquer device_id.
    clean_topic: str = "greenhouse/+/clean"
    # Prefixo usado para publicar dados tratados: <prefix>/<device_id>/clean
    clean_topic_prefix: str = "greenhouse"
    device_id: str = "estufa-01"

    def raw_topic_for(self, device_id: str) -> str:
        return f"{self.clean_topic_prefix}/{device_id}/raw"

    def clean_topic_for(self, device_id: str) -> str:
        return f"{self.clean_topic_prefix}/{device_id}/clean"


class InfluxSettings(BaseModel):
    """Conexão com o banco de séries temporais InfluxDB 2.x."""

    url: str = "http://localhost:8086"
    token: str = "dev-token-estufa-inteligente"
    org: str = "ufjf"
    bucket: str = "estufa"


class SimSettings(BaseModel):
    """Parâmetros do simulador de sensores."""

    interval_seconds: float = 2.0
    seed: int = 42
    # Probabilidades usadas para injetar imperfeições realistas nos dados.
    missing_prob: float = 0.04
    spike_prob: float = 0.03


class ApiSettings(BaseModel):
    """Parâmetros do serviço de API (cloud)."""

    host: str = "0.0.0.0"
    port: int = 8000


class Settings(BaseSettings):
    """Configuração raiz da aplicação."""

    model_config = SettingsConfigDict(
        env_prefix="GH_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    mqtt: MqttSettings = Field(default_factory=MqttSettings)
    influx: InfluxSettings = Field(default_factory=InfluxSettings)
    sim: SimSettings = Field(default_factory=SimSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)


@lru_cache
def get_settings() -> Settings:
    """Retorna uma instância única (cacheada) das configurações."""

    return Settings()
