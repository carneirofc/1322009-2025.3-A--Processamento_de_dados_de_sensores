# Estufa Inteligente — Relatório Técnico Final

**Projeto Integrador — Processamento de Dados de Sensores (1322009 — 2025.3-A)**
Departamento de Ciência da Computação — UFJF
Autor: Claudio Ferreira Carneiro

> Sistema IoT **simulado** para monitoramento ambiental e automação da irrigação
> em uma estufa inteligente. Todo o ciclo de vida do dado é contemplado —
> aquisição, comunicação, pré-processamento, armazenamento, integração e
> visualização — **sem hardware físico**: os dados emergem da simulação de
> sensores imperfeitos, de forma totalmente reprodutível (semente fixa).

Este relatório é **reprodutível**: todos os números e figuras são gerados pelos
scripts do repositório (ver [§9 — Como reproduzir](#9-como-reproduzir)).

---

## Sumário

1. [Visão geral e objetivos](#1-visão-geral-e-objetivos)
2. [Variáveis, frequência e características dos dados (4.2)](#2-variáveis-frequência-e-características-dos-dados-42)
3. [Comunicação e arquitetura de transmissão (4.3)](#3-comunicação-e-arquitetura-de-transmissão-43)
4. [Pipeline de pré-processamento (4.4)](#4-pipeline-de-pré-processamento-44)
5. [Armazenamento e modelagem de dados (4.5)](#5-armazenamento-e-modelagem-de-dados-45)
6. [Integração de dados e arquitetura do sistema (4.6)](#6-integração-de-dados-e-arquitetura-do-sistema-46)
7. [Visualização de dados (4.7)](#7-visualização-de-dados-47)
8. [Documentação, justificativas e ferramentas (4.8)](#8-documentação-justificativas-e-ferramentas-48)
9. [Como reproduzir](#9-como-reproduzir)
10. [Conclusão](#10-conclusão)

---

## 1. Visão geral e objetivos

A escassez de recursos hídricos pressiona a agricultura — responsável pela maior
parte das retiradas mundiais de água doce [@fao2020] —, o que impulsiona a
agricultura de precisão e digital [@inamasu2011; @bernardi2014]. Nesse cenário, a
Internet das Coisas (IoT) viabiliza o monitoramento contínuo e a decisão
automatizada [@gubbi2013], tipicamente organizada nas camadas de borda, névoa e
nuvem [@bahga2014; @shi2016]. Em estufas, o uso de IoT já é consolidado
[@farooq2022; @hosny2024], abrangendo desde implementações de pequeno porte
[@volosciuc2024] até sistemas de apoio à decisão em tempo real [@sacaleanu2024] —
contexto em que este trabalho se insere.

A proposta é um sistema de **estufa inteligente** que monitora variáveis
ambientais e do solo e **aciona automaticamente a irrigação** quando a umidade
do solo cai abaixo de um limiar, modulando a decisão por temperatura e umidade
do ar. Como não há sensores físicos, a aquisição é substituída por uma
**simulação fiel de instrumentação**: cada sensor mede um estado físico
verdadeiro e o degrada com ruído, viés, deriva, quantização, lacunas e falhas.

O sistema é um **monorepo** gerenciado com [uv](https://docs.astral.sh/uv/),
organizado nas camadas **edge → fog → cloud**. A arquitetura é documentada como
código seguindo o **modelo C4** — os diagramas a seguir são gerados a partir de
uma especificação [Structurizr DSL](structurizr/workspace.dsl) e renderizados com
PlantUML (ver [§9](#9-como-reproduzir)).

**C4 — Nível 1 · Contexto do sistema:**

![C4 — Diagrama de Contexto](structurizr/structurizr-context.svg)

**C4 — Nível 2 · Containers (edge → fog → cloud):**

![C4 — Diagrama de Containers](structurizr/structurizr-containers.svg)

| Camada | Componente | Papel | Requisito |
|---|---|---|---|
| Edge | `services/simulator` | Gera leituras sintéticas e publica em MQTT | 4.2, 4.3 |
| Fog | `services/preprocessor` | Pipeline de pré-processamento, gravação e republicação do dado tratado | 4.3–4.5 |
| Fog | `services/actuator` | Consome o dado tratado (MQTT), decide e aciona a irrigação | 4.4, 4.6 |
| Cloud | `services/api` | API REST de consulta das séries e da irrigação | 4.6 |
| Cloud | Grafana / Matplotlib | Dashboards e gráficos | 4.7 |
| Lib | `libs/greenhouse-common` | Modelos, simulação, pipeline e decisão (reuso) | 4.2, 4.4 |

**Estado de validação do projeto** (ver [§9](#9-como-reproduzir)):

- ✅ 13/13 testes automatizados passando (`uv run pytest`)
- ✅ Lint limpo (`ruff` — `select = E, F, I, UP, B`)
- ✅ Dataset e evidências gerados de forma reprodutível (semente = 42)

---

## 2. Variáveis, frequência e características dos dados (4.2)

### 2.1 Variáveis monitoradas

Cinco variáveis cobrem o microclima e o solo da estufa. As faixas físicas
válidas são metadados de domínio (usados tanto na simulação quanto na validação)
— definidos em [`models.py`](../../libs/greenhouse-common/src/greenhouse_common/models.py):

| Variável | Chave | Unidade | Faixa física válida | Sensor real análogo |
|---|---|---|---:|---|
| Temperatura do ar | `air_temperature` | °C | −5 a 60 | DHT22 / SHT31 |
| Umidade relativa do ar | `air_humidity` | % | 0 a 100 | DHT22 / SHT31 |
| Umidade do solo | `soil_moisture` | % | 0 a 100 | sensor capacitivo |
| Temperatura do solo | `soil_temperature` | °C | −5 a 55 | DS18B20 |
| Luminosidade | `luminosity` | lux | 0 a 120 000 | BH1750 |

```python
# libs/greenhouse-common/src/greenhouse_common/models.py
VARIABLES = (
    Variable("air_temperature", "Temperatura do ar", "°C", -5.0, 60.0),
    Variable("air_humidity", "Umidade relativa do ar", "%", 0.0, 100.0),
    Variable("soil_moisture", "Umidade do solo", "%", 0.0, 100.0),
    Variable("soil_temperature", "Temperatura do solo", "°C", -5.0, 55.0),
    Variable("luminosity", "Luminosidade", "lux", 0.0, 120000.0),
)
```

**Por que estas variáveis.** As cinco grandezas formam o conjunto mínimo que
descreve o microclima e o solo relevantes à irrigação, espelhando estufas IoT da
literatura [@volosciuc2024]:

- **Umidade do solo** — variável de controle primária; é o que efetivamente
  dispara a irrigação. As demais a contextualizam.
- **Temperatura e umidade do ar** — governam a *demanda evaporativa*: ar quente e
  seco acelera a perda de água do solo, justificando antecipar a irrigação antes
  mesmo de o solo atingir o limiar (ver §4.7).
- **Temperatura do solo** — condiciona a atividade das raízes e a absorção de
  água, e serve de checagem de coerência física com a temperatura do ar.
- **Luminosidade** — principal motor do ciclo diurno e, com a temperatura, da
  evapotranspiração; indica também a janela de fotossíntese da planta.

**Por que estes sensores.** Os análogos são instrumentos de baixo custo
consagrados em IoT, o que torna a simulação representativa de uma implantação real
e fundamenta as imperfeições modeladas adiante (§2.3):

- **DHT22 / SHT31** (ar) — módulos digitais de temperatura e umidade; o DHT22 é
  barato e mais ruidoso, o SHT31 é mais preciso e estável.
- **Sensor capacitivo** (umidade do solo) — preferível ao resistivo por não
  corroer os eletrodos, ao custo de leitura mais ruidosa e sensível à calibração.
- **DS18B20** (temperatura do solo) — sonda digital 1-Wire à prova d'água,
  estável e de baixa deriva, própria para enterrar.
- **BH1750** (luminosidade) — fotômetro digital que entrega *lux* diretamente,
  com faixa ampla (0 a 120 000 lux), da noite ao sol pleno.

### 2.2 Frequência de coleta

| Modo | Frequência | Uso |
|---|---|---|
| Streaming (simulador → MQTT) | 1 leitura / 2 s (configurável) | operação em tempo real |
| Lote (análise/evidências) | 1 leitura / 60 s, 1440 amostras = 24 h | este relatório |

**Justificativa.** Variáveis ambientais de estufa têm dinâmica lenta (minutos a
horas). Uma amostragem de **1/min** captura com folga o ciclo diurno e os
transientes de irrigação, sem desperdiçar banda, energia do nó de borda nem
espaço de armazenamento. A frequência é parametrizável (`--freq`) para estudos
de sensibilidade.

### 2.3 Características intencionais dos dados (ruídos, falhas e lacunas)

Cada variável é medida por um **sensor independente** modelado como dispositivo
físico imperfeito ([`sensors.py`](../../libs/greenhouse-common/src/greenhouse_common/sensors.py)).
O dado bruto **emerge** do comportamento do sensor ao longo do tempo:

| Imperfeição | Modelagem | Efeito no dado |
|---|---|---|
| **Ruído** | gaussiano, `noise_std` por sensor | dispersão em torno do valor real |
| **Viés (bias)** | offset constante de calibração | erro sistemático |
| **Deriva (drift)** | passeio aleatório lento | desvio que cresce no tempo |
| **Quantização** | passo do conversor A/D (`resolution`) | discretização |
| **Dropout** | prob. ≈ 4 % de não reportar | **lacunas** (dados faltantes) |
| **Spike** | prob. ≈ 3 % de salto grosseiro | **outliers** transitórios |
| **Stuck-at** | sensor "travado" repetindo o valor | leituras congeladas |

```python
# libs/greenhouse-common/src/greenhouse_common/sensors.py  (Sensor.measure)
if self.rng.random() < spec.dropout_prob:
    return None                                  # lacuna (dado faltante)

self._drift += self.rng.normal(0.0, spec.drift_per_hour * dt_hours)
measured = true_value + spec.bias + self._drift  # viés + deriva
measured += self.rng.normal(0.0, spec.noise_std) # ruído de medição

if self.rng.random() < spec.spike_prob:          # outlier transitório
    direction = self.rng.choice([-1.0, 1.0])
    measured += direction * self.rng.uniform(
        spec.spike_magnitude, 2.0 * spec.spike_magnitude
    )
return self._quantize(float(measured))
```

**Parâmetros por sensor.** Cada sensor recebe uma especificação (`SensorSpec`)
com a ordem de grandeza típica do instrumento real. Os valores efetivamente
usados na simulação são:

| Sensor | Ruído (σ) | Deriva/h | Viés | Resolução A/D | Spike (escala) |
|---|---:|---:|---:|---:|---:|
| Temperatura do ar | 0,4 °C | 0,05 °C | +0,2 °C | 0,1 °C | 10 °C |
| Umidade do ar | 1,5 % | 0,15 % | −0,5 % | 0,5 % | 12 % |
| Umidade do solo | 0,8 % | 0,08 % | 0,0 % | 0,1 % | 12 % |
| Temperatura do solo | 0,3 °C | 0,03 °C | +0,1 °C | 0,1 °C | 8 °C |
| Luminosidade | 1500 lux | 200 lux | 0 lux | 100 lux | 6000 lux |

Comuns a todos: **dropout ≈ 4 %** (lacuna) e **spike ≈ 3 %** (outlier); o
*stuck-at* tem probabilidade baixa (0,1–0,2 %). Cada sensor possui seu próprio
gerador aleatório, de modo que as falhas são **independentes entre sensores**,
porém reprodutíveis (semente fixa).

**Por que os valores diferem.** Cada imperfeição reproduz um fenômeno físico real
e foi escalada à grandeza correspondente:

- **Ruído** — agitação térmica/elétrica do transdutor e do conversor A/D; a escala
  acompanha a variável (σ de 1500 lux na luminosidade, que vai a 120 000 lux,
  contra 0,3 °C na temperatura do solo, bem mais estável).
- **Viés** — erro de calibração de fábrica, um *offset* constante; sensores
  digitais estáveis (solo) recebem viés próximo de zero.
- **Deriva** — envelhecimento e sujeira deslocam a leitura lentamente (passeio
  aleatório); a umidade do ar deriva mais (0,15 %/h) que a sonda DS18B20 do solo
  (0,03 °C/h), refletindo a maior estabilidade desta.
- **Quantização** — o passo do conversor A/D (0,1 °C, 100 lux, …) discretiza a
  leitura, gerando os "degraus" visíveis nas séries.
- **Dropout, spike e stuck-at** — falhas de transmissão e contato: perda de
  pacote (lacuna), leitura espúria por interferência ou contato intermitente, e
  sensor "congelado" repetindo o último valor. São exatamente as patologias que o
  pré-processamento (§4) precisa detectar e corrigir.

A figura abaixo mostra, para a temperatura do ar, o **sinal real** (verde) e a
**leitura degradada** do sensor (vermelho), com lacunas (linhas cinza) e spikes
bem afastados da curva:

![Degradação do sinal pelo sensor](figuras/02_degradacao_sensor.png)

Visão geral das **5 variáveis brutas** simuladas em 24 h (note a luminosidade
zerada à noite e os spikes em todas as séries):

![Dados brutos simulados](figuras/03_dados_brutos.png)

> **Modelo físico de fundo (o que os sensores observam).** O estado verdadeiro
> vem de um `Environment`
> ([`simulation.py`](../../libs/greenhouse-common/src/greenhouse_common/simulation.py)):
> temperatura do ar em ciclo diurno (média 24 °C, amplitude 7 °C, pico no meio da
> tarde), luminosidade acompanhando a luz do dia (0 à noite, pico ~85 000 lux ao
> meio-dia), umidade do ar inversamente ligada à temperatura, temperatura do solo
> como versão amortecida e atrasada da do ar, e umidade do solo em
> **dente-de-serra** — decai por evapotranspiração (acentuada por calor/luz) e é
> reabastecida ao cruzar o limiar (~28 % → 65 %). Os sensores **medem esse estado
> e o degradam**, de modo que o dado bruto emerge da física somada à instrumentação.

---

## 3. Comunicação e arquitetura de transmissão (4.3)

### 3.1 Protocolo: MQTT para telemetria, HTTP para consulta

A telemetria sensor → sistema usa **MQTT**; a consulta de dados pelo
usuário/aplicações usa **HTTP (REST)**. São escolhas complementares:

| Critério | MQTT (telemetria) | HTTP/REST (consulta) |
|---|---|---|
| Modelo | publish/subscribe (desacoplado) | request/response |
| Overhead | mínimo (cabeçalho ~2 bytes) | maior (cabeçalhos HTTP) |
| Latência | baixa (conexão persistente) | maior (handshake por requisição) |
| Confiabilidade | QoS 0/1/2 | depende da aplicação |
| Escalabilidade | fan-out via broker | 1:1 |
| Melhor para | muitos sensores, banda restrita | dashboards, integração externa |

**Justificativa.** Para **N sensores** publicando continuamente em uma rede
possivelmente instável e de baixa banda, MQTT é o padrão de fato
[@oasis2019; @farooq2022]: o **broker** desacopla produtores e consumidores, o
**QoS 1** garante entrega *ao menos uma vez*, e a conexão persistente reduz
latência e consumo. Já a **API REST** é ideal para
acesso sob demanda por navegadores, BI e serviços de terceiros.

### 3.2 Fluxo de dados e tópicos

```mermaid
flowchart LR
    SIM["simulator (edge)"] -- "greenhouse/estufa-01/raw<br/>QoS 1" --> MQTT["Mosquitto"]
    MQTT -- "greenhouse/+/raw" --> PRE["preprocessor (fog)"]
    PRE -- "greenhouse/estufa-01/clean" --> MQTT
    PRE -- "grava raw/clean" --> INF[("InfluxDB")]
    MQTT -- "greenhouse/+/clean" --> ACT["actuator (fog)"]
    ACT -- "registra irrigação" --> INF
```

- **`greenhouse/<device_id>/raw`** — leituras brutas publicadas pelo simulador;
  assinadas pelo **preprocessor**.
- **`greenhouse/<device_id>/clean`** — leituras tratadas republicadas pelo
  preprocessor; assinadas pelo **actuator**, que decide a irrigação.
- O `+` (em `greenhouse/+/raw` e `greenhouse/+/clean`) é um *wildcard* que assina
  **todos** os dispositivos com uma única inscrição.

A serialização usa **JSON** validado por Pydantic (legível, interoperável):

```python
# libs/greenhouse-common/src/greenhouse_common/models.py
class GreenhouseReading(BaseModel):
    device_id: str = "estufa-01"
    timestamp: datetime = Field(default_factory=_utcnow)
    air_temperature: float | None = None   # Optional: sensor pode falhar (lacuna)
    # ... demais variáveis ...
    def to_mqtt_payload(self) -> bytes:
        return self.model_dump_json().encode("utf-8")
```

```python
# services/simulator/src/simulator/main.py
client.publish(topic, reading.to_mqtt_payload(), qos=1)
```

Em um ambiente de produção, recomenda-se complementar essa camada de comunicação
com TLS (porta 8883), autenticação por usuário/senha ou certificados e o mecanismo
*Last Will and Testament* (LWT) do MQTT para a detecção de nós offline.

---

## 4. Pipeline de pré-processamento (4.4)

Núcleo analítico do projeto. Transforma dados brutos simulados em informação
confiável em **quatro etapas modulares e testáveis**
([`pipeline.py`](../../libs/greenhouse-common/src/greenhouse_common/pipeline.py)):

```mermaid
flowchart LR
    RAW["Dados brutos<br/>(ruído, lacunas, outliers)"] --> V["1. Validação<br/>faixa física → NaN"]
    V --> O["2. Outliers<br/>filtro de Hampel → NaN"]
    O --> I["3. Imputação<br/>interpolação temporal"]
    I --> F["4. Filtragem<br/>média móvel / Kalman"]
    F --> CLEAN["Dados tratados"]
```

A figura central abaixo mostra o efeito **estágio a estágio** sobre a temperatura
do ar — do bruto ruidoso (①) ao sinal tratado praticamente sobreposto ao valor
real (⑤), com **RMSE caindo de 2,63 °C para 0,34 °C (87 % melhor)**:

![Pipeline estágio a estágio](figuras/04_pipeline_estagios.png)

### 4.1 Etapa 1 — Validação (conhecimento de domínio)

Valores fisicamente impossíveis (ex.: umidade > 100 %, temperatura de 200 °C
vinda de um spike) são descartados (viram `NaN`) usando as faixas de domínio:

```python
def validate_ranges(df):
    for key in VARIABLE_KEYS:
        var = VARIABLES_BY_KEY[key]
        invalid = (out[key] < var.valid_min) | (out[key] > var.valid_max)
        out.loc[invalid, key] = np.nan   # marca p/ imputação posterior
    return out, violations
```

> No dataset de 24 h isso removeu **357** valores fora de faixa — 352 deles na
> luminosidade (spikes negativos durante a noite, fisicamente impossíveis).

### 4.2 Etapa 2 — Detecção de outliers (filtro de Hampel)

Método **estatístico robusto**: para cada ponto, compara-se o desvio em relação
à **mediana móvel** com um múltiplo do **MAD** (Median Absolute Deviation).
Diferente da média/desvio-padrão, mediana e MAD **não são distorcidos pelos
próprios outliers** — ideal para spikes.

```python
def hampel_mask(series, window=7, n_sigmas=3.0):
    med = series.rolling(window, center=True, min_periods=1).median()
    abs_dev = (series - med).abs()
    mad = abs_dev.rolling(window, center=True, min_periods=1).median()
    scale = 1.4826 * mad                 # MAD → desvio-padrão robusto
    threshold = n_sigmas * scale
    return (abs_dev > threshold) & (threshold > 0)
```

![Detecção de outliers (Hampel)](figuras/05_outliers_hampel.png)

> **Por que Hampel e não z-score?** Em séries com spikes, a média e o
> desvio-padrão clássicos são "puxados" pelos extremos, mascarando os próprios
> outliers. A versão robusta (mediana + MAD) é o critério recomendado para
> sinais de sensores [@hosny2024]. Detectados: **412** outliers nas 5 variáveis.

### 4.3 Etapa 3 — Tratamento de dados faltantes (imputação)

Lacunas originais (dropouts) **somadas** aos pontos removidos nas etapas 1–2 são
reconstruídas por **interpolação temporal** (respeita o espaçamento real entre
amostras), com preenchimento das bordas:

```python
def impute_missing(df):
    method = "time" if isinstance(out.index, pd.DatetimeIndex) else "linear"
    for key in VARIABLE_KEYS:
        out[key] = out[key].interpolate(method=method, limit_direction="both")
        out[key] = out[key].ffill().bfill()   # bordas
    return out
```

![Imputação por interpolação temporal](figuras/06_imputacao_zoom.png)

> **Por que interpolação temporal?** Variáveis ambientais são contínuas e
> suaves; em lacunas curtas a interpolação linear no tempo é mais fiel que a
> média ou a última observação, e não introduz degraus. Resultado: **0 dados
> faltantes** após a etapa (de 317 lacunas + 357 fora de faixa + 412 outliers).

### 4.4 Etapa 4 — Filtragem de ruído (média móvel e Kalman)

Duas técnicas implementadas e intercambiáveis:

- **Média móvel** centrada (padrão) — simples, eficaz, sem parâmetros.
- **Filtro de Kalman 1D** — modelo de valor aproximadamente constante; pondera
  dinamicamente medição × estimativa conforme a incerteza.

```python
# Filtro de Kalman escalar (núcleo)
for i, z in enumerate(values):
    if np.isnan(z):
        estimate[i] = x; p = p + process_var; continue
    p = p + process_var                 # predição
    k = p / (p + measurement_var)       # ganho de Kalman
    x = x + k * (z - x)                 # atualização
    p = (1 - k) * p
    estimate[i] = x
```

![Média móvel vs. Kalman](figuras/07_filtros_ma_vs_kalman.png)

> **Comparação.** Neste dataset a **média móvel** teve RMSE ligeiramente menor
> (0,338 vs 0,441 na temperatura do ar): o Kalman, sintonizado para sinal quase
> constante, introduz uma pequena defasagem nas subidas/descidas rápidas do
> ciclo diurno. Ambos reduzem fortemente o ruído; a média móvel foi adotada como
> padrão por simplicidade e robustez.

### 4.5 Orquestração e ordem das etapas

```python
def run_pipeline(df, *, filter_method="moving_average", ...):
    validated, report.out_of_range = validate_ranges(df)
    no_outliers, report.outliers   = detect_outliers(validated, ...)
    imputed  = impute_missing(no_outliers)   # reconstrói lacunas + outliers
    filtered = filter_noise(imputed, method=filter_method, ...)
    return filtered, report
```

A **ordem importa**: validar e remover outliers **antes** de imputar garante que
valores inconsistentes não contaminem a interpolação; filtrar **por último**
suaviza o ruído residual já com a série completa.

### 4.6 Evidências quantitativas (antes vs. depois)

Comparação geral bruto × tratado (24 h, todas as variáveis):

![Antes vs. depois](figuras/08_antes_depois_geral.png)

**Tabela 1 — Impacto por variável** (semente = 42, n = 1440):

| Variável | Faltantes (antes) | Fora de faixa | Outliers | Faltantes (depois) | σ antes | σ depois | Redução σ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Temperatura do ar | 75 | 0 | 90 | **0** | 5,65 | 4,95 | 12,5 % |
| Umidade rel. do ar | 61 | 5 | 84 | **0** | 9,55 | 9,03 | 5,4 % |
| Umidade do solo | 64 | 0 | 97 | **0** | 10,04 | 9,38 | 6,5 % |
| Temperatura do solo | 63 | 0 | 77 | **0** | 3,15 | 2,47 | 21,4 % |
| Luminosidade | 54 | 352 | 64 | **0** | 32 939 | 32 324 | 1,9 % |

**Total de pontos corrigidos: 1086** (317 lacunas + 357 fora de faixa + 412 outliers).

**Tabela 2 — Aproximação ao sinal verdadeiro (RMSE vs. ground truth)** — métrica
mais forte, pois compara com o valor real conhecido da simulação:

| Variável | RMSE bruto | RMSE tratado | Melhora |
|---|---:|---:|---:|
| Temperatura do ar | 2,63 | 0,34 | **87,1 %** |
| Umidade rel. do ar | 3,26 | 0,92 | **71,6 %** |
| Umidade do solo | 3,51 | 0,72 | **79,4 %** |
| Temperatura do solo | 1,93 | 0,17 | **91,1 %** |
| Luminosidade | 2066,7 | 1079,8 | **47,8 %** |

![Métricas de impacto](figuras/09_metricas.png)

> **Interpretação.** A redução do **desvio-padrão** mede suavização; a redução do
> **RMSE vs. real** mede *acurácia* — e é onde o ganho é dramático (até 91 %),
> porque a imputação corrige lacunas/outliers que não aparecem só na variância.
> A luminosidade melhora menos em σ (sua variância é dominada pelo ciclo
> dia/noite real, não pelo ruído), mas ainda cai ~48 % em RMSE.

### 4.7 Decisão de irrigação sobre o dado tratado

A regra de decisão opera **sobre os dados limpos**, com histerese (liga em 30 %,
desliga em 60 %) e antecipação por calor/ar seco. Ela é executada pelo **serviço
atuador** (§6.2), que reage por evento à leitura tratada publicada no broker:

```python
if soil_moisture <= t.soil_moisture_on:          # 30 %
    return True, f"umidade do solo {soil_moisture:.1f}% <= limiar"
if soil_moisture < t.soil_moisture_off:          # zona intermediária
    if air_temperature >= t.hot_air_temperature: return True, "...ar quente..."
    if air_humidity   <= t.low_air_humidity:     return True, "...ar seco..."
return False, "umidade do solo adequada"
```

![Decisão de irrigação](figuras/10_irrigacao.png)

> O gráfico evidencia o ciclo fechado: a umidade tratada decai suavemente, cruza
> o limiar (~15 h), a **irrigação é acionada** (faixa verde) e o solo é
> reabastecido. Sobre dado **bruto**, os spikes provocariam acionamentos
> espúrios — o pré-processamento é o que torna a automação confiável.

---

## 5. Armazenamento e modelagem de dados (4.5)

### 5.1 Escolha: banco de séries temporais (InfluxDB 2.x)

| Opção | Adequação a este caso |
|---|---|
| Relacional (SQLite/Postgres) | bom para dados transacionais; *overhead* em séries densas e *time-range queries* |
| NoSQL documento (MongoDB) | flexível; sem otimização nativa para janelas temporais/downsampling |
| **Séries temporais (InfluxDB)** | **ideal**: indexação por tempo, compressão, retenção, *downsampling*, integração nativa com Grafana |

**Justificativa.** O dado é intrinsecamente **timestamped e append-only**, com
consultas quase sempre por **intervalo de tempo** ("últimos 30 min"). Um TSDB é
construído exatamente para isso: alta taxa de escrita, compressão eficiente e
políticas de retenção/compressão de primeira classe.

### 5.2 Modelagem (schema)

Dois *measurements*; **tags** indexadas para filtro, **fields** para valores:

| Measurement | Tags | Fields | Observação |
|---|---|---|---|
| `leitura` | `device`, `stage` (`raw`\|`clean`) | `air_temperature`, `air_humidity`, `soil_moisture`, `soil_temperature`, `luminosity` | a tag `stage` guarda bruto **e** tratado lado a lado |
| `irrigacao` | `device` | `irrigar` (int 0/1), `motivo` (str) | trilha de auditoria da decisão (gravada pelo `actuator`) |

```python
# services/preprocessor/src/preprocessor/main.py
point = Point("leitura").tag("device", reading.device_id).tag("stage", stage)
for key in VARIABLE_KEYS:
    value = getattr(reading, key)
    if value is not None:
        point = point.field(key, float(value))
return point.time(reading.timestamp, WritePrecision.NS)
```

- **Organização temporal:** timestamp em nanossegundos (`WritePrecision.NS`).
- **Retenção:** bucket `estufa` com **90 dias** (`docker-compose.yaml`).
- **Cardinalidade:** tags de baixa cardinalidade (`device`, `stage`) evitam
  explosão de séries — boa prática em InfluxDB.
- **Compressão/downsampling:** em produção, *tasks* de continuous query podem
  agregar para resoluções menores (ex.: média a cada 5 min) em buckets de longo
  prazo.

---

## 6. Integração de dados e arquitetura do sistema (4.6)

### 6.1 Distribuição edge / fog / cloud

| Camada | Onde processa | O quê |
|---|---|---|
| **Edge** | nó do sensor | aquisição e publicação MQTT (mínimo processamento) |
| **Fog** | gateway local | **pré-processamento** (`preprocessor`) e **decisão/atuação** (`actuator`) perto da fonte → menor latência e operação mesmo com a nuvem indisponível |
| **Cloud** | servidor central | armazenamento (InfluxDB), consulta (API) e visualização (Grafana) |

Colocar o pipeline e a atuação no **fog** é uma decisão de arquitetura: a limpeza
e a decisão de irrigação são **críticas em latência** e devem continuar
funcionando mesmo com a nuvem indisponível.

### 6.2 Integração orientada a eventos + API REST

Dois estilos de integração coexistem:

- **Orientada a eventos (MQTT):** o broker desacopla produtores e consumidores. O
  **`actuator`** é um consumidor concreto desse modelo — assina `greenhouse/+/clean`
  e reage à leitura tratada **por evento (push)**, com baixa latência e sem
  consultar o banco. Novos consumidores (alertas, outro nó de borda, um app web
  via WebSockets na 9001) só precisam assinar o tópico, sem se acoplar ao InfluxDB.
- **API REST (FastAPI):** integração síncrona para dashboards e terceiros.

```python
# services/api/src/api/main.py  (consulta da última leitura tratada)
@app.get("/latest")
def latest(device: str = Query("estufa-01")):
    flux = f'''from(bucket: "{settings.influx.bucket}")
      |> range(start: -1h)
      |> filter(fn: (r) => r._measurement == "leitura")
      |> filter(fn: (r) => r.stage == "clean")
      |> last()'''
    # ... monta {device, time, values} ...
```

| Endpoint | Descrição |
|---|---|
| `GET /health` | conectividade com o InfluxDB |
| `GET /variables` | metadados das variáveis |
| `GET /readings?variable=&stage=raw\|clean&minutes=` | série temporal (bruta ou tratada) |
| `GET /latest` | última leitura tratada por dispositivo |
| `GET /irrigation` | histórico das decisões de irrigação |

A documentação interativa (OpenAPI/Swagger) é gerada automaticamente e fica disponível na rota `/docs`.

```mermaid
flowchart LR
    subgraph edge["Edge"]
      SIM[simulator]
    end
    subgraph fog["Fog"]
      MQTT[Mosquitto]; PRE[preprocessor]; ACT[actuator]
    end
    subgraph cloud["Cloud"]
      INF[(InfluxDB)]; API[FastAPI]; GRAF[Grafana]
    end
    SIM --> MQTT --> PRE --> INF
    PRE -. clean .-> MQTT
    MQTT -. clean .-> ACT --> INF
    INF --> API
    INF --> GRAF
```

### 6.3 Detalhamento C4 — componentes e fluxo dinâmico

**C4 — Nível 3 · Componentes do `preprocessor`** (o núcleo analítico, decomposto
em responsabilidades testáveis — assinatura, janela, pipeline, gravação e
republicação):

![C4 — Componentes do Preprocessor](structurizr/structurizr-components.svg)

**C4 — Visão dinâmica** · o caminho de **uma leitura** ponta a ponta, numerado na
ordem de execução: aquisição → tratamento (`preprocessor`) → republicação no
broker → **consumo e decisão pelo `actuator`** → registro da irrigação:

![C4 — Fluxo dinâmico](structurizr/structurizr-flow.svg)

### 6.4 Validação ao vivo do fluxo ponta a ponta

A infraestrutura (`docker compose up -d`) e os serviços foram **executados de
fato** e o caminho completo foi verificado em tempo real:

`simulator → MQTT → preprocessor → InfluxDB (raw/clean) + …/clean → actuator → InfluxDB (irrigação) → API REST / Grafana`

| Verificação | Resultado observado |
|---|---|
| `GET /health` | `{"status":"ok","influxdb":true}` |
| `GET /latest` | valores atuais (ex.: solo 48,9 % · ar 30,5 °C · umidade 67 % · luz 83 667 lux) |
| `GET /readings?stage=raw` | série bruta crescendo (18 pontos / 10 min) |
| `GET /readings?stage=clean` | série tratada crescendo (19 pontos / 10 min) |
| `GET /irrigation` | decisões registradas pelo `actuator` (ex.: `irrigar=False — umidade do solo 44,6% adequada`) |
| Grafana | datasource `InfluxDB-Estufa` + dashboard "Estufa Inteligente" provisionados e ativos |

**Validação do seam `clean → actuator`.** Publicando leituras tratadas em
`greenhouse/+/clean`, confirmou-se que o `actuator` as consome, decide, aciona a
válvula (simulada — registrada em log) e grava a decisão no InfluxDB — pontos
`irrigacao` confirmados por consulta Flux. Trecho real do log do `actuator`
(leituras de teste com a umidade do solo variando):

```text
estufa-01 >>> VÁLVULA ABERTA — umidade do solo 18.0% <= limiar 30%
estufa-01 soil=18.0 irrigar=True (umidade do solo 18.0% <= limiar 30%)
estufa-01 >>> VÁLVULA FECHADA — umidade do solo 70.0% adequada
estufa-01 >>> VÁLVULA ABERTA — umidade do solo 22.0% <= limiar 30%
```

No `preprocessor`, cada leitura gera a versão tratada e a republica em `.../clean`
(`estufa-01 soil raw=38.5 -> clean=50.6 (republicado em .../clean)`).

> **Relógio do simulador.** No modo *streaming* o estado físico evolui em ritmo
> acelerado (`time_scale`), mas cada leitura é carimbada com o **tempo real de
> medição** — assim os dados aparecem "agora" em janelas relativas (API
> `range(-1h)`, Grafana `now-30m`) em vez de no futuro.

---

## 7. Visualização de dados (4.7)

Duas frentes complementares:

1. **Grafana** (tempo real) — dashboard **provisionado por código** em
   [`infra/grafana`](../../infra/grafana) (datasource InfluxDB + dashboard
   "Estufa Inteligente"). Mostra umidade
   do solo bruto × tratado, demais variáveis e a decisão de irrigação.
2. **Matplotlib** (análise/relatório) — todas as figuras deste documento,
   reprodutíveis por script.

Painel de monitoramento gerado a partir dos dados simulados (estilo dashboard),
ilustrando a proposta de visualização:

![Painel de monitoramento](figuras/11_dashboard.png)

> O painel combina **KPIs** (últimos valores), a **umidade do solo com a faixa de
> irrigação**, o **clima** (temperatura × umidade do ar em eixo duplo) e a
> **luminosidade** — exatamente as visões que um operador de estufa acompanharia.

---

## 8. Documentação, justificativas e ferramentas (4.8)

### 8.1 Ferramentas utilizadas e justificativa

| Ferramenta | Papel | Por quê |
|---|---|---|
| **Python 3.12** | linguagem | ecossistema científico maduro |
| **uv** | gerência de pacotes/monorepo | rápido, *workspaces*, reprodutível (`uv.lock`) |
| **NumPy / Pandas** | simulação e processamento | séries temporais e vetorização |
| **SciPy** | suporte numérico | utilitários de processamento de sinais |
| **Pydantic / pydantic-settings** | modelos e configuração | validação + config por `.env` |
| **paho-mqtt** | cliente MQTT | telemetria pub/sub |
| **InfluxDB 2.x** | armazenamento | banco de séries temporais |
| **FastAPI** | API REST | OpenAPI automático, assíncrono |
| **Matplotlib** | gráficos | evidências do relatório |
| **Grafana** | dashboards | visualização em tempo real |
| **Mosquitto** | broker MQTT | leve e padrão de mercado |
| **Docker Compose** | infraestrutura | sobe broker + TSDB + Grafana com um comando |
| **Structurizr + PlantUML** | diagramas C4 | arquitetura como código (DSL → PlantUML) |
| **pytest / ruff** | testes e lint | qualidade e regressão |

### 8.2 Qualidade, reprodutibilidade e organização

- **Reprodutibilidade:** toda aleatoriedade usa `numpy.random.Generator` com
  **semente fixa**; os mesmos números/figuras são regeráveis a qualquer momento.
- **Testes:** 13 testes cobrem validação, Hampel, imputação, filtros, pipeline
  completo, decisão e *round-trip* MQTT.
- **Modularidade:** a lib `greenhouse-common` é reutilizada por todos os serviços
  (mesma lógica em *streaming* e em lote).
- **Lint:** `ruff` com regras `E, F, I, UP, B`.

---

## 9. Como reproduzir

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e Docker (apenas para a infra).

```bash
# 1. Ambiente
uv sync --all-packages
cp .env.example .env

# 2. Testes + lint
uv run pytest          # 13 passed
uv run ruff check .    # All checks passed!

# 3. Gerar o dataset simulado (com sinal verdadeiro p/ RMSE)
uv run python scripts/generate_dataset.py --days 1 --truth

# 4. Evidências mínimas (4.4) e figuras completas do relatório
uv run python notebooks/generate_evidence.py
uv run python notebooks/generate_report_figures.py   # -> docs/relatorio/figuras/

# 4b. (Opcional) Regenerar os diagramas C4 (Structurizr DSL -> PlantUML), via Docker
docker run --rm -v "$PWD/docs/relatorio/structurizr:/work" structurizr/structurizr \
  export -workspace /work/workspace.dsl -format plantuml -output /work
docker run --rm -v "$PWD/docs/relatorio/structurizr:/work" plantuml/plantuml \
  -tpng -Sdpi=150 "/work/structurizr-*.puml"

# 5. (Opcional) Infra + serviços em tempo real
docker compose up -d
uv run --package simulator simulator
uv run --package preprocessor preprocessor
uv run --package actuator actuator
uv run --package api api      # http://localhost:8000/docs
# Grafana: http://localhost:3000   InfluxDB: http://localhost:8086
```

Arquivos-fonte das evidências:
- Pipeline: [`pipeline.py`](../../libs/greenhouse-common/src/greenhouse_common/pipeline.py)
- Simulação/sensores: [`simulation.py`](../../libs/greenhouse-common/src/greenhouse_common/simulation.py), [`sensors.py`](../../libs/greenhouse-common/src/greenhouse_common/sensors.py)
- Figuras: [`notebooks/generate_report_figures.py`](../../notebooks/generate_report_figures.py)
- Modelo C4 (Structurizr DSL): [`structurizr/workspace.dsl`](structurizr/workspace.dsl)
- Métricas brutas: [`figuras/metrics.json`](figuras/metrics.json)

---

## 10. Conclusão

O projeto cobre **todo o ciclo de vida do dado de sensor** — da aquisição
simulada à visualização — com decisões técnicas justificadas em cada camada. O
**núcleo de pré-processamento** demonstra, com evidências quantitativas e
visuais, ganhos expressivos de qualidade: **1086 pontos corrigidos**, **0 dados
faltantes** ao final e **redução de RMSE de até 91 %** frente ao sinal real.
Sobre o dado tratado, a **decisão automatizada de irrigação** torna-se confiável,
evitando os acionamentos espúrios que o ruído bruto provocaria.

A arquitetura **edge → fog → cloud** com **MQTT + InfluxDB + FastAPI + Grafana** —
na qual o tratamento (`preprocessor`) e a atuação (`actuator`) são desacoplados
por eventos no broker —, empacotada em um monorepo reprodutível e testado,
constitui uma base realista e extensível para um sistema de estufa inteligente em
produção.

## Referências {.unnumbered}

::: {#refs}
:::
