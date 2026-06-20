"""Pré-processador de dados da estufa (camada de névoa / fog).

Fluxo do serviço:

1. Assina o tópico MQTT de dados brutos (``greenhouse/+/raw``).
2. Mantém uma janela deslizante das últimas leituras por dispositivo.
3. A cada nova leitura, executa o pipeline de pré-processamento sobre a janela
   (validação → outliers → imputação → filtragem) e extrai o valor tratado mais
   recente.
4. Aplica a regra de decisão de irrigação sobre os dados já tratados.
5. Persiste no InfluxDB os pontos brutos (``stage=raw``), tratados
   (``stage=clean``) e a decisão de irrigação.
6. Republica a leitura tratada em ``greenhouse/<device>/clean``.

Execução::

    uv run --package preprocessor preprocessor
"""

from __future__ import annotations

import logging
import signal
from collections import defaultdict, deque

import paho.mqtt.client as mqtt
import pandas as pd
from greenhouse_common.config import get_settings
from greenhouse_common.decision import decide_from_reading
from greenhouse_common.models import VARIABLE_KEYS, GreenhouseReading
from greenhouse_common.pipeline import run_pipeline
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [preprocessor] %(levelname)s %(message)s",
)
log = logging.getLogger("preprocessor")

WINDOW = 60  # nº de leituras mantidas por dispositivo para o pipeline


class Preprocessor:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.buffers: dict[str, deque[GreenhouseReading]] = defaultdict(
            lambda: deque(maxlen=WINDOW)
        )
        self.influx = InfluxDBClient(
            url=self.settings.influx.url,
            token=self.settings.influx.token,
            org=self.settings.influx.org,
        )
        self.write_api = self.influx.write_api(write_options=SYNCHRONOUS)
        self.bucket = self.settings.influx.bucket

        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id="preprocessor"
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    # ── MQTT callbacks ──
    def _on_connect(self, client, userdata, flags, reason_code, properties):  # noqa: ANN001
        topic = self.settings.mqtt.raw_topic
        client.subscribe(topic, qos=1)
        log.info("Conectado; assinando %s", topic)

    def _on_message(self, client, userdata, msg):  # noqa: ANN001
        try:
            reading = GreenhouseReading.from_mqtt_payload(msg.payload)
        except Exception:  # noqa: BLE001
            log.exception("Payload inválido em %s", msg.topic)
            return

        device = reading.device_id
        self.buffers[device].append(reading)
        cleaned = self._process(device)
        if cleaned is None:
            return

        decision = decide_from_reading(cleaned)
        self._persist(reading, cleaned, decision)
        self._republish(cleaned)

        log.info(
            "%s soil raw=%s -> clean=%s | irrigar=%s (%s)",
            device,
            _fmt(reading.soil_moisture),
            _fmt(cleaned.soil_moisture),
            decision.irrigate,
            decision.reason,
        )

    # ── Núcleo: aplica o pipeline sobre a janela e devolve a última leitura ──
    def _process(self, device: str) -> GreenhouseReading | None:
        buf = self.buffers[device]
        if not buf:
            return None
        df = pd.DataFrame(
            [{"timestamp": r.timestamp, **{k: getattr(r, k) for k in VARIABLE_KEYS}} for r in buf]
        ).set_index("timestamp")
        cleaned_df, _ = run_pipeline(df)
        last = cleaned_df.iloc[-1]
        return GreenhouseReading(
            device_id=device,
            timestamp=buf[-1].timestamp,
            **{k: float(last[k]) for k in VARIABLE_KEYS},
        )

    # ── Persistência no InfluxDB ──
    def _persist(self, raw, clean, decision) -> None:
        points = [
            self._reading_point(raw, stage="raw"),
            self._reading_point(clean, stage="clean"),
            Point("irrigacao")
            .tag("device", decision.device_id)
            .field("irrigar", int(decision.irrigate))
            .field("motivo", decision.reason)
            .time(decision.timestamp, WritePrecision.NS),
        ]
        try:
            self.write_api.write(bucket=self.bucket, record=points)
        except Exception:  # noqa: BLE001
            log.exception("Falha ao gravar no InfluxDB")

    def _reading_point(self, reading: GreenhouseReading, *, stage: str) -> Point:
        point = Point("leitura").tag("device", reading.device_id).tag("stage", stage)
        for key in VARIABLE_KEYS:
            value = getattr(reading, key)
            if value is not None:
                point = point.field(key, float(value))
        return point.time(reading.timestamp, WritePrecision.NS)

    # ── Republicação dos dados tratados ──
    def _republish(self, cleaned: GreenhouseReading) -> None:
        topic = self.settings.mqtt.clean_topic_for(cleaned.device_id)
        self.client.publish(topic, cleaned.to_mqtt_payload(), qos=1)

    def run(self) -> None:
        self.client.connect(
            self.settings.mqtt.host,
            self.settings.mqtt.port,
            self.settings.mqtt.keepalive,
        )
        log.info(
            "Gravando no InfluxDB %s (bucket=%s, org=%s)",
            self.settings.influx.url,
            self.bucket,
            self.settings.influx.org,
        )
        self.client.loop_forever()

    def close(self) -> None:
        try:
            self.client.disconnect()
        finally:
            self.influx.close()


def _fmt(value: float | None) -> str:
    return f"{value:.1f}" if value is not None else "—"


def main() -> None:
    app = Preprocessor()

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
