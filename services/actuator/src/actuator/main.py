"""Atuador de irrigação da estufa (camada de névoa / fog).

Fecha o laço de controle reagindo, em tempo real, à leitura **já tratada** que o
preprocessor publica em ``greenhouse/<device>/clean``. A reação é orientada a
evento (push), de baixa latência e independente da nuvem — diferentemente de uma
consulta periódica ao banco (pull). É o consumidor que dá sentido à republicação
do dado tratado no broker.

Fluxo do serviço:

1. Assina o tópico MQTT de dados tratados (``greenhouse/+/clean``).
2. A cada leitura tratada, aplica a regra de decisão de irrigação.
3. Aciona a válvula (simulada — registrada em log) quando o estado muda.
4. Registra a decisão (trilha de auditoria) no InfluxDB (measurement ``irrigacao``).

Execução::

    uv run --package actuator actuator
"""

from __future__ import annotations

import logging
import signal

import paho.mqtt.client as mqtt
from greenhouse_common.config import get_settings
from greenhouse_common.decision import decide_from_reading
from greenhouse_common.models import GreenhouseReading, IrrigationDecision
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [actuator] %(levelname)s %(message)s",
)
log = logging.getLogger("actuator")


class Actuator:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.influx = InfluxDBClient(
            url=self.settings.influx.url,
            token=self.settings.influx.token,
            org=self.settings.influx.org,
        )
        self.write_api = self.influx.write_api(write_options=SYNCHRONOUS)
        self.bucket = self.settings.influx.bucket
        # Estado atual da válvula por dispositivo (aciona só na transição).
        self._valve_open: dict[str, bool] = {}

        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id="actuator"
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    # ── MQTT callbacks ──
    def _on_connect(self, client, userdata, flags, reason_code, properties):  # noqa: ANN001
        topic = self.settings.mqtt.clean_topic
        client.subscribe(topic, qos=1)
        log.info("Conectado; assinando %s", topic)

    def _on_message(self, client, userdata, msg):  # noqa: ANN001
        try:
            reading = GreenhouseReading.from_mqtt_payload(msg.payload)
        except Exception:  # noqa: BLE001
            log.exception("Payload inválido em %s", msg.topic)
            return

        decision = decide_from_reading(reading)
        self._actuate(decision)
        self._record(decision)
        log.info(
            "%s soil=%s irrigar=%s (%s)",
            decision.device_id,
            _fmt(decision.soil_moisture),
            decision.irrigate,
            decision.reason,
        )

    # ── Acionamento da válvula (simulado): só registra na mudança de estado ──
    def _actuate(self, decision: IrrigationDecision) -> None:
        device = decision.device_id
        if decision.irrigate != self._valve_open.get(device):
            estado = "ABERTA" if decision.irrigate else "FECHADA"
            log.info("%s >>> VÁLVULA %s — %s", device, estado, decision.reason)
            self._valve_open[device] = decision.irrigate

    # ── Trilha de auditoria no InfluxDB ──
    def _record(self, decision: IrrigationDecision) -> None:
        point = (
            Point("irrigacao")
            .tag("device", decision.device_id)
            .field("irrigar", int(decision.irrigate))
            .field("motivo", decision.reason)
            .time(decision.timestamp, WritePrecision.NS)
        )
        try:
            self.write_api.write(bucket=self.bucket, record=point)
        except Exception:  # noqa: BLE001
            log.exception("Falha ao registrar a decisão no InfluxDB")

    def run(self) -> None:
        self.client.connect(
            self.settings.mqtt.host,
            self.settings.mqtt.port,
            self.settings.mqtt.keepalive,
        )
        log.info("Atuador ativo; decidindo a irrigação sobre %s", self.settings.mqtt.clean_topic)
        self.client.loop_forever()

    def close(self) -> None:
        try:
            self.client.disconnect()
        finally:
            self.influx.close()


def _fmt(value: float | None) -> str:
    return f"{value:.1f}" if value is not None else "—"


def main() -> None:
    app = Actuator()

    def _stop(signum, frame):  # noqa: ANN001, ARG001
        log.info("Encerrando…")
        app.client.disconnect()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    try:
        app.run()
    finally:
        app.close()


if __name__ == "__main__":
    main()
