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

> 🇺🇸 English version: [`README.md`](../README.md)
> · Relatório técnico completo (ABNT): [`relatorio/…__Claudio-Ferreira-Carneiro.pdf`](relatorio/1322009-2025.3-A-PROCESSAMENTO%20DE%20DADOS%20DE%20SENSORES__Claudio-Ferreira-Carneiro.pdf)
> · Tema e escopo: [`Tema_Escopo_Projeto_Integrador.docx`](Tema_Escopo_Projeto_Integrador.docx)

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

### Contrato de fluxo de dados

A junção entre cada componente é **JSON validado por schema sobre MQTT** e um
**schema InfluxDB com tags** — não há objetos compartilhados em processo entre os
serviços, de modo que cada um pode ser implantado, escalado ou reescrito de forma
independente.

- O `preprocessor` é o único escritor do measurement `leitura`; o `actuator` é o
  único escritor de `irrigacao`. A API e o Grafana são consumidores somente
  leitura.
- O tópico `clean` é a costura de integração entre *processamento* e *controle*:
  o atuador nunca vê o dado bruto, então o laço de controle sempre reage a valores
  filtrados (ver [Controle por borda](#controle-por-borda)).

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

## Como funciona (aprofundamento técnico)

Esta seção é para quem quer o *porquê* por trás do projeto. O ponto interessante é
que o dado não é "mockado" — ele é produzido por uma simulação em duas camadas que
o pipeline de pré-processamento precisa, então, recuperar.

### 1. O dado é conquistado, não inventado — modelo de sensor

Cada variável é lida por um **sensor simulado independente**
([`sensors.py`](../libs/greenhouse-common/src/greenhouse_common/sensors.py)) que
mede o valor ambiental *verdadeiro* e o degrada com artefatos reais de
instrumentação, de forma reprodutível:

| Artefato | Modelo | O que o pipeline faz |
|---|---|---|
| **Ruído** de medição | gaussiano aditivo, `noise_std` por variável | suaviza (etapa 4) |
| **Viés** de calibração | offset constante | tolerado (fora de escopo) |
| **Deriva** (drift) | passeio aleatório: `drift += N(0, drift_per_hour·dt)` | tolerado / lento |
| **Quantização** | arredondamento ao passo `resolution` do A/D | tolerado |
| **Dropout** | com prob. `dropout_prob` o sensor retorna `None` | imputa (etapa 3) |
| **Spike** | com prob. `spike_prob`, salto transitório `±[m, 2m]` | rejeita (etapa 2) |
| **Stuck-at** | trava o último valor, recupera de forma estocástica | rejeita + imputa |

Cada sensor possui um **RNG filho** derivado da semente mestra
(`np.random.default_rng(rng.integers(0, 2**32))`), de modo que as falhas são
*independentes entre sensores* porém *globalmente reprodutíveis* — reexecutar com
a mesma semente reproduz exatamente a mesma sequência de falhas.

### 2. O "mundo verdadeiro" — ambiente físico

[`simulation.py`](../libs/greenhouse-common/src/greenhouse_common/simulation.py)
modela a verdade-terrestre que os sensores observam:

- Um **ciclo diurno**: a temperatura do ar tem pico no meio da tarde (deslocado do
  pico de luz), a luminosidade segue uma meia-senoide clampada de luz do dia, a
  umidade do ar é inversamente acoplada à temperatura e a temperatura do solo é
  uma cópia amortecida/atrasada da temperatura do ar.
- Uma **curva dente-de-serra de umidade do solo**: a umidade decai continuamente
  (evapotranspiração, acentuada por calor/luz) e é reabastecida ao cruzar o limiar
  de irrigação — padrão coerente com, e que exercita, a lógica de decisão
  automatizada.

O simulador em streaming desacopla dois relógios: um **relógio simulado** avançado
por `time_scale` (padrão 600×), para que um dia inteiro ocorra em minutos, enquanto
cada leitura é carimbada com o **tempo real (wall-clock)** da medição. Isso mantém
os pontos "agora" para consultas de janela relativa (API `range(-1h)`, Grafana
`now-30m`), em vez de jogá-los para o futuro.

### 3. O núcleo — pipeline de pré-processamento

[`pipeline.py`](../libs/greenhouse-common/src/greenhouse_common/pipeline.py)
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

1. **Validação** — valores fora da faixa física plausível de cada variável viram
   `NaN` (conhecimento de domínio).
2. **Detecção de outliers** — **filtro de Hampel**: um ponto é outlier quando se
   afasta da mediana móvel local mais do que `n_sigmas` desvios robustos estimados
   via MAD (`σ̂ = 1.4826 · MAD`). Uma escala robusta global serve de piso, para que
   um spike isolado em vizinhança localmente constante (onde o MAD local colapsa a
   0) não passe despercebido.
3. **Imputação** — interpolação temporal ciente do índice (`method="time"`) para
   lacunas e pontos removidos, com preenchimento de bordas (`ffill`/`bfill`).
4. **Filtragem de ruído** — média móvel centrada (padrão) ou um **filtro de Kalman
   1D** escalar (modelo de valor constante) que, sem ajuste, estima a variância de
   medição a partir da variância das primeiras diferenças.

A **ordem é deliberada**: validar e remover outliers *antes* de imputar, para que a
interpolação não seja contaminada pelos próprios valores que deveria reconstruir;
filtrar *por último*, suavizando o ruído residual sobre a série já completa.
`run_pipeline` devolve um `PipelineReport` quantificando violações, outliers e o
std antes/depois de cada variável. Sobre um conjunto de 24 h, o tratamento corrige
~1086 pontos, elimina todos os dados faltantes e reduz o erro frente ao sinal
verdadeiro (RMSE) em até **91%**.

### 4. Streaming vs. lote — uma biblioteca, dois modos

O mesmo núcleo `greenhouse-common` alimenta tanto o lote offline
(`generate_dataframe`, usado por evidências e testes) quanto o stream ao vivo. O
`preprocessor` mantém uma **janela deslizante por dispositivo**
(`deque(maxlen=60)`) e reexecuta o pipeline completo a cada nova mensagem, emitindo
a última amostra tratada. Isso garante que o serviço em streaming produza
exatamente o que a análise em lote produziria — a diferença é só o janelamento, não
a lógica.

### 5. Controle por borda

O `actuator` fecha o laço de forma **orientada a evento (push)**: reage a cada
leitura tratada que o preprocessor republica, com baixa latência e sem depender da
nuvem (nunca consulta o InfluxDB). O comando da válvula é **acionado na borda** —
registra um acionamento apenas na *transição* de estado — e a própria regra de
decisão carrega **histerese** (limiares distintos de liga/desliga) para evitar
chaveamento em torno do ponto de corte. Toda decisão é gravada no InfluxDB como
trilha de auditoria.

## Variáveis monitoradas

Definidas em
[`models.py`](../libs/greenhouse-common/src/greenhouse_common/models.py):

| Variável | Chave | Unidade | Faixa física | Sensor análogo |
|---|---|---|---:|---|
| Temperatura do ar | `air_temperature` | °C | −5 a 60 | DHT22 / SHT31 |
| Umidade rel. do ar | `air_humidity` | % | 0 a 100 | DHT22 / SHT31 |
| Umidade do solo | `soil_moisture` | % | 0 a 100 | capacitivo |
| Temperatura do solo | `soil_temperature` | °C | −5 a 55 | DS18B20 |
| Luminosidade | `luminosity` | lux | 0 a 120 000 | BH1750 |

## Decisão de irrigação

Regra em [`decision.py`](../libs/greenhouse-common/src/greenhouse_common/decision.py),
aplicada **sobre o dado tratado**, com histerese e antecipação por demanda
evaporativa:

- **Liga** quando `soil_moisture ≤ 30%`.
- **Não liga** quando `soil_moisture ≥ 60%`.
- Na **zona intermediária** (30–60%), antecipa a irrigação se o ar estiver
  **quente** (`air_temperature ≥ 32°C`) ou **seco** (`air_humidity ≤ 35%`).
- Sem leitura de umidade do solo, opta pela decisão **segura** de não irrigar.

---

## Comunicação (MQTT)

Telemetria via **MQTT** (QoS 1); payload em **JSON** validado por Pydantic nas duas
pontas (testado em round-trip).

| Tópico | Conteúdo |
|---|---|
| `greenhouse/<device_id>/raw` | leituras brutas publicadas pelo simulador |
| `greenhouse/<device_id>/clean` | leituras tratadas republicadas pelo preprocessor |

O preprocessor assina `greenhouse/+/raw` e o actuator assina `greenhouse/+/clean`
(o `+` é um *wildcard* que casa qualquer dispositivo com uma única inscrição).

## Armazenamento (InfluxDB 2.x)

Banco de séries temporais; **tags** indexadas para filtro, **fields** para
valores. Bucket `estufa`, organização `ufjf`, retenção de **90 dias**.

| Measurement | Tags | Fields |
|---|---|---|
| `leitura` | `device`, `stage` (`raw`\|`clean`) | as 5 variáveis monitoradas |
| `irrigacao` | `device` | `irrigar` (0/1), `motivo` (texto) |

A tag `stage` guarda dado bruto **e** tratado lado a lado, permitindo comparação
direta no Grafana com uma única consulta separada por tag.

## API REST

Servida por FastAPI; documentação interativa (OpenAPI/Swagger) em `/docs`.

| Método | Endpoint | Descrição |
|---|---|---|
| `GET` | `/health` | conectividade com o InfluxDB |
| `GET` | `/variables` | lista as variáveis monitoradas |
| `GET` | `/readings?variable=&stage=raw\|clean&minutes=&device=` | série temporal (bruta ou tratada) |
| `GET` | `/latest?device=` | última leitura tratada por dispositivo |
| `GET` | `/irrigation?minutes=&device=` | histórico das decisões de irrigação |

Os limites das consultas são validados pelo FastAPI (`minutes` é `1..1440`, `stage`
casa `^(raw|clean)$`), de modo que as consultas Flux são construídas a partir de
entradas restritas.

## Configuração

Centralizada em
[`config.py`](../libs/greenhouse-common/src/greenhouse_common/config.py) via
`pydantic-settings`, com prefixo `GH_` e delimitador `__` para grupos aninhados.
O mesmo `.env` configura tanto o `docker-compose` quanto os serviços Python, num
único ponto de verdade.

```bash
GH_MQTT__HOST=localhost          # broker MQTT
GH_INFLUX__BUCKET=estufa         # bucket do InfluxDB
GH_SIM__SEED=42                  # semente da simulação (reprodutibilidade)
GH_SIM__INTERVAL_SECONDS=2.0     # cadência do simulador em streaming
```

Ver [`.env.example`](../.env.example) para a lista completa.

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
