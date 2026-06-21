# Estufa Inteligente — Sistema IoT (simulado)

Projeto Integrador da disciplina **Processamento de Dados de Sensores
(1322009-2025.3-A)** — Departamento de Ciência da Computação, UFJF.

Sistema IoT **totalmente simulado** para monitoramento ambiental e automação da
irrigação em uma estufa inteligente. Todo o ciclo de vida do dado de sensor é
contemplado — **aquisição, comunicação, pré-processamento, armazenamento,
integração e visualização** — sem hardware físico: os dados emergem de uma
simulação fiel de instrumentação, na qual cada sensor degrada um estado físico
verdadeiro com ruído, viés, deriva, quantização, lacunas e falhas, de forma
**reprodutível** (semente fixa).

`Python ≥ 3.12` · `uv` (monorepo) · `MQTT` · `InfluxDB 2.x` · `FastAPI` ·
`Grafana` · `Docker Compose` · Licença MIT

> Relatório técnico completo (ABNT): [`docs/relatorio/RELATORIO_FINAL.pdf`](docs/relatorio/RELATORIO_FINAL.pdf)
> · Tema e escopo: [`docs/Tema_Escopo_Projeto_Integrador.docx`](docs/Tema_Escopo_Projeto_Integrador.docx)

---

## Arquitetura

O sistema é um **monorepo** gerenciado com [uv](https://docs.astral.sh/uv/),
organizado nas camadas **edge → fog → cloud**. Os serviços de aplicação (Python)
rodam localmente via `uv run`; a infraestrutura (broker, banco e dashboards) sobe
em containers via Docker Compose.

```mermaid
flowchart LR
    subgraph edge["Edge"]
        SIM["simulator<br/>(sensores simulados)"]
    end
    subgraph fog["Fog"]
        MQTT["Mosquitto<br/>(broker MQTT)"]
        PRE["preprocessor<br/>pipeline + republica clean"]
        ACT["actuator<br/>decide + aciona"]
    end
    subgraph cloud["Cloud"]
        INFLUX[("InfluxDB<br/>séries temporais")]
        API["api<br/>(FastAPI)"]
        GRAF["Grafana<br/>(dashboards)"]
    end

    SIM -- "greenhouse/+/raw" --> MQTT
    MQTT -- "raw" --> PRE
    PRE -- "leitura raw/clean" --> INFLUX
    PRE -- "greenhouse/+/clean" --> MQTT
    MQTT -- "clean" --> ACT
    ACT -- "irrigacao" --> INFLUX
    INFLUX --> API
    INFLUX --> GRAF
```

| Camada | Componente | Papel | Requisito |
|---|---|---|---|
| Edge | `services/simulator` | Gera leituras sintéticas (ruído, lacunas, outliers) e publica em MQTT | 4.2, 4.3 |
| Fog | `services/preprocessor` | Pipeline de pré-processamento, gravação no InfluxDB e republicação do dado tratado | 4.3–4.5 |
| Fog | `services/actuator` | Consome o dado tratado (MQTT), decide e aciona a irrigação | 4.4, 4.6 |
| Cloud | `services/api` | API REST (FastAPI) de consulta das séries e da irrigação | 4.6 |
| Cloud | InfluxDB / Grafana | Armazenamento em séries temporais e dashboards | 4.5, 4.7 |
| Lib | `libs/greenhouse-common` | Modelos, simulação, pipeline, decisão e configuração (reuso) | 4.2, 4.4 |

## Estrutura do repositório

```
.
├── docker-compose.yaml              # infra: Mosquitto + InfluxDB + Grafana
├── pyproject.toml                   # workspace uv (raiz) + ruff/pytest
├── .python-version                  # Python 3.12
├── .env.example                     # template de configuração (prefixo GH_)
├── infra/
│   ├── mosquitto/mosquitto.conf     # config do broker MQTT
│   └── grafana/                     # provisionamento de datasource + dashboards
├── libs/greenhouse-common/          # biblioteca compartilhada (núcleo + testes)
│   └── src/greenhouse_common/
│       ├── models.py                # GreenhouseReading, Variable, VARIABLES
│       ├── config.py                # Settings (pydantic-settings)
│       ├── sensors.py               # modelo de sensor imperfeito
│       ├── simulation.py            # estado físico verdadeiro (Environment)
│       ├── pipeline.py              # pré-processamento (4 etapas)
│       └── decision.py              # regra de decisão de irrigação
├── services/
│   ├── simulator/                   # edge — publica leituras em MQTT
│   ├── preprocessor/                # fog — trata, grava e republica (clean)
│   ├── actuator/                    # fog — decide e aciona a irrigação (consome clean)
│   └── api/                         # cloud — API REST (FastAPI)
├── scripts/generate_dataset.py      # simula os sensores -> data/raw/*.csv
├── notebooks/
│   ├── generate_evidence.py         # evidências do pré-processamento (4.4)
│   └── generate_report_figures.py   # figuras do relatório
├── data/raw/                        # datasets gerados (ignorado pelo git)
└── docs/                            # relatório final + evidências geradas
```

## Stack tecnológica

| Ferramenta | Papel | Por quê |
|---|---|---|
| **Python 3.12** | linguagem | ecossistema científico maduro |
| **uv** | gerência de pacotes/monorepo | rápido, *workspaces*, reprodutível (`uv.lock`) |
| **NumPy / Pandas / SciPy** | simulação e processamento | séries temporais e vetorização |
| **Pydantic / pydantic-settings** | modelos e configuração | validação + config via `.env` |
| **paho-mqtt** + **Mosquitto** | telemetria | pub/sub leve, padrão de mercado |
| **InfluxDB 2.x** | armazenamento | banco de séries temporais |
| **FastAPI** | API REST | OpenAPI automático, assíncrono |
| **Matplotlib** | gráficos | evidências do relatório |
| **Grafana** | dashboards | visualização em tempo real |
| **Docker Compose** | infraestrutura | sobe broker + TSDB + Grafana com um comando |
| **pytest / ruff** | testes e lint | qualidade e regressão |

---

## Pré-requisitos

- [uv](https://docs.astral.sh/uv/) (gerenciador de pacotes/ambientes)
- Docker + Docker Compose (apenas para a infraestrutura)

## Início rápido

```bash
# 1. Instalar dependências (cria o .venv e instala todo o workspace)
uv sync --all-packages
cp .env.example .env

# 2. Gerar o dataset simulado e as evidências (NÃO exige Docker)
uv run python scripts/generate_dataset.py --days 1 --truth
uv run python notebooks/generate_evidence.py        # -> docs/evidencias/

# 3. Subir a infraestrutura (Mosquitto + InfluxDB + Grafana)
docker compose up -d

# 4. Rodar os serviços (cada um em um terminal)
uv run --package simulator simulator        # edge: publica leituras simuladas
uv run --package preprocessor preprocessor  # fog: trata, grava e republica (clean)
uv run --package actuator actuator          # fog: decide e aciona a irrigação (consome clean)
uv run --package api api                     # cloud: http://localhost:8000/docs
```

Endpoints da infraestrutura:

| Serviço | Endereço | Credenciais padrão |
|---|---|---|
| API (FastAPI) | <http://localhost:8000/docs> | — |
| Grafana | <http://localhost:3000> | `admin` / `admin` |
| InfluxDB | <http://localhost:8086> | `admin` / `estufa-admin-123` |
| MQTT (Mosquitto) | `localhost:1883` (WS: `9001`) | — |

Opções úteis do gerador de dataset: `--days`, `--freq` (s), `--seed`,
`--devices estufa-01 estufa-02`, `--long`, `--missing-prob`, `--spike-prob`.

---

## Pipeline de pré-processamento (núcleo — 4.4)

Implementado em
[`pipeline.py`](libs/greenhouse-common/src/greenhouse_common/pipeline.py),
transforma dados brutos simulados em informação confiável em **quatro etapas
modulares e testáveis**:

```mermaid
flowchart LR
    RAW["Dados brutos<br/>(ruído, lacunas, outliers)"] --> V["1. Validação<br/>faixa física → NaN"]
    V --> O["2. Outliers<br/>filtro de Hampel → NaN"]
    O --> I["3. Imputação<br/>interpolação temporal"]
    I --> F["4. Filtragem<br/>média móvel / Kalman"]
    F --> CLEAN["Dados tratados"]
```

1. **Validação** — descarta valores fora da faixa física plausível de cada
   variável (conhecimento de domínio).
2. **Detecção de outliers** — filtro de Hampel (mediana móvel + MAD), robusto a
   spikes.
3. **Imputação** — interpolação temporal para lacunas e pontos removidos.
4. **Filtragem de ruído** — média móvel centrada (padrão) ou filtro de Kalman 1D.

A **ordem importa**: validar e remover outliers antes de imputar evita contaminar
a interpolação; filtrar por último suaviza o ruído residual sobre a série
completa. Sobre um conjunto de 24 h, o tratamento corrige ~1086 pontos, elimina
os dados faltantes e reduz o erro frente ao sinal verdadeiro (RMSE) em até 91%.

## Variáveis monitoradas

Definidas em
[`models.py`](libs/greenhouse-common/src/greenhouse_common/models.py):

| Variável | Chave | Unidade | Faixa física | Sensor análogo |
|---|---|---|---:|---|
| Temperatura do ar | `air_temperature` | °C | −5 a 60 | DHT22 / SHT31 |
| Umidade rel. do ar | `air_humidity` | % | 0 a 100 | DHT22 / SHT31 |
| Umidade do solo | `soil_moisture` | % | 0 a 100 | capacitivo |
| Temperatura do solo | `soil_temperature` | °C | −5 a 55 | DS18B20 |
| Luminosidade | `luminosity` | lux | 0 a 120 000 | BH1750 |

## Decisão de irrigação

Regra em [`decision.py`](libs/greenhouse-common/src/greenhouse_common/decision.py),
aplicada **sobre o dado tratado**, com histerese e antecipação por demanda
evaporativa:

- **Liga** quando `soil_moisture ≤ 30%`.
- **Não liga** quando `soil_moisture ≥ 60%`.
- Na **zona intermediária** (30–60%), antecipa a irrigação se o ar estiver
  **quente** (`air_temperature ≥ 32°C`) ou **seco** (`air_humidity ≤ 35%`).
- Sem leitura de umidade do solo, opta pela decisão **segura** de não irrigar.

---

## Comunicação (MQTT)

Telemetria via **MQTT** (QoS 1); payload em **JSON** validado por Pydantic.

| Tópico | Conteúdo |
|---|---|
| `greenhouse/<device_id>/raw` | leituras brutas publicadas pelo simulador |
| `greenhouse/<device_id>/clean` | leituras tratadas republicadas pelo preprocessor |

O preprocessor assina `greenhouse/+/raw` (o `+` é um *wildcard* que casa qualquer
dispositivo com uma única inscrição).

## Armazenamento (InfluxDB 2.x)

Banco de séries temporais; **tags** indexadas para filtro, **fields** para
valores. Bucket `estufa`, organização `ufjf`, retenção de **90 dias**.

| Measurement | Tags | Fields |
|---|---|---|
| `leitura` | `device`, `stage` (`raw`\|`clean`) | as 5 variáveis monitoradas |
| `irrigacao` | `device` | `irrigar` (0/1), `motivo` (texto) |

A tag `stage` guarda dado bruto **e** tratado lado a lado, permitindo comparação
direta no Grafana.

## API REST

Servida por FastAPI; documentação interativa (OpenAPI/Swagger) em `/docs`.

| Método | Endpoint | Descrição |
|---|---|---|
| `GET` | `/health` | conectividade com o InfluxDB |
| `GET` | `/variables` | lista as variáveis monitoradas |
| `GET` | `/readings?variable=&stage=raw\|clean&minutes=&device=` | série temporal (bruta ou tratada) |
| `GET` | `/latest?device=` | última leitura tratada por dispositivo |
| `GET` | `/irrigation?minutes=&device=` | histórico das decisões de irrigação |

## Configuração

Centralizada em
[`config.py`](libs/greenhouse-common/src/greenhouse_common/config.py) via
`pydantic-settings`, com prefixo `GH_` e delimitador `__` para grupos aninhados.
O mesmo `.env` configura tanto o `docker-compose` quanto os serviços Python.

```bash
GH_MQTT__HOST=localhost          # broker MQTT
GH_INFLUX__BUCKET=estufa         # bucket do InfluxDB
GH_SIM__SEED=42                  # semente da simulação (reprodutibilidade)
GH_SIM__INTERVAL_SECONDS=2.0     # cadência do simulador em streaming
```

Ver [`.env.example`](.env.example) para a lista completa.

---

## Testes e qualidade

```bash
uv run pytest          # suíte de testes (validação, Hampel, imputação, filtros,
                       # pipeline completo, decisão e round-trip MQTT)
uv run ruff check .    # lint (regras E, F, I, UP, B)
```

## Reprodutibilidade

Toda aleatoriedade usa `numpy.random.Generator` com **semente fixa** (padrão 42),
de modo que dataset, evidências e figuras são regeráveis de forma determinística.
A lib `greenhouse-common` é reutilizada por todos os serviços, garantindo a mesma
lógica em *streaming* (MQTT) e em lote (análise).

## Licença

MIT — ver `pyproject.toml`. Autor: Claudio Ferreira Carneiro.
