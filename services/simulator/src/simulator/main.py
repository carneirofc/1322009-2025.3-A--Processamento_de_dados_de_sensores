"""Simulador de sensores da estufa (camada de borda / edge).

Gera leituras sintéticas — com ruído, lacunas e outliers — e as publica no
broker MQTT, no tópico ``greenhouse/<device_id>/raw``. Representa o nó de
percepção/borda do sistema descrito na arquitetura do projeto.

Execução::

    uv run --package simulator simulator
"""

from __future__ import annotations

import logging
import signal
import time

import paho.mqtt.client as mqtt
from greenhouse_common.config import get_settings
from greenhouse_common.simulation import GreenhouseSimulator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [simulator] %(levelname)s %(message)s",
)
log = logging.getLogger("simulator")

_running = True


def _handle_stop(signum, frame):  # noqa: ANN001, ARG001
    global _running
    log.info("Sinal recebido (%s); encerrando…", signum)
    _running = False


def main() -> None:
    settings = get_settings()
    device_id = settings.mqtt.device_id
    topic = settings.mqtt.raw_topic_for(device_id)

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id=f"simulator-{device_id}"
    )
    client.connect(settings.mqtt.host, settings.mqtt.port, settings.mqtt.keepalive)
    client.loop_start()
    log.info(
        "Conectado a mqtt://%s:%s; publicando em %s a cada %.1fs",
        settings.mqtt.host,
        settings.mqtt.port,
        topic,
        settings.sim.interval_seconds,
    )

    sim = GreenhouseSimulator(
        seed=settings.sim.seed,
        interval_seconds=settings.sim.interval_seconds,
        missing_prob=settings.sim.missing_prob,
        spike_prob=settings.sim.spike_prob,
    )

    try:
        for reading in sim.stream():
            if not _running:
                break
            reading.device_id = device_id
            client.publish(topic, reading.to_mqtt_payload(), qos=1)
            log.info(
                "raw soil=%s air_t=%s",
                _fmt(reading.soil_moisture),
                _fmt(reading.air_temperature),
            )
            time.sleep(settings.sim.interval_seconds)
    finally:
        client.loop_stop()
        client.disconnect()
        log.info("Simulador encerrado.")


def _fmt(value: float | None) -> str:
    return f"{value:.1f}" if value is not None else "—"


if __name__ == "__main__":
    main()
