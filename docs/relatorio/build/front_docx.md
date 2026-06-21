::: {custom-style="Capa"}
![](figuras/ufjf-logo.png){width=5cm}
:::

::: {custom-style="Capa"}
**UNIVERSIDADE FEDERAL DE JUIZ DE FORA**
:::

::: {custom-style="Capa"}
DEPARTAMENTO DE CIÊNCIA DA COMPUTAÇÃO
:::

::: {custom-style="Capa"}
1322009-2025.3-A — PROCESSAMENTO DE DADOS DE SENSORES
:::

::: {custom-style="CapaEspaco"}
Claudio Ferreira Carneiro
:::

::: {custom-style="CapaTitulo"}
**SISTEMA IoT PARA MONITORAMENTO E AUTOMAÇÃO DE IRRIGAÇÃO EM ESTUFA INTELIGENTE**
:::

::: {custom-style="CapaRodape"}
Leopoldina-MG
:::

::: {custom-style="Capa"}
2025
:::

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

::: {custom-style="Capa"}
Claudio Ferreira Carneiro
:::

::: {custom-style="CapaTitulo"}
**SISTEMA IoT PARA MONITORAMENTO E AUTOMAÇÃO DE IRRIGAÇÃO EM ESTUFA INTELIGENTE**
:::

::: {custom-style="Natureza"}
Trabalho apresentado como Projeto Integrador da disciplina Processamento de Dados de Sensores (1322009-2025.3-A), do Departamento de Ciência da Computação da Universidade Federal de Juiz de Fora.
:::

::: {custom-style="CapaRodape"}
Leopoldina-MG
:::

::: {custom-style="Capa"}
2025
:::

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

::: {custom-style="Capa"}
**RESUMO**
:::

Este relatório apresenta o desenvolvimento e a avaliação de um sistema de Internet das
Coisas (IoT), totalmente simulado, para o monitoramento ambiental e a automação da
irrigação em uma estufa inteligente. A solução contempla todo o ciclo de vida do dado de
sensor — aquisição, comunicação, pré-processamento, armazenamento, integração e
visualização — sem hardware físico: os dados emergem de uma simulação fiel de
instrumentação, na qual cada sensor degrada o estado físico verdadeiro com ruído, viés,
deriva, quantização, lacunas e falhas, de forma totalmente reprodutível (semente fixa). O
sistema foi implementado como um monorepo Python organizado nas camadas edge, fog e cloud,
integrando o protocolo MQTT, o banco de séries temporais InfluxDB, uma API REST em FastAPI
e dashboards no Grafana. O núcleo analítico é um pipeline de pré-processamento em quatro
etapas: validação por faixa física, detecção de outliers pelo filtro de Hampel, imputação
por interpolação temporal e filtragem de ruído por média móvel e filtro de Kalman. Sobre
um conjunto de 24 horas, o tratamento corrigiu 1086 pontos, eliminou os dados faltantes e
reduziu o erro em relação ao sinal verdadeiro (RMSE) em até 91%, tornando confiável a
decisão automática de irrigação. Conclui-se que a arquitetura proposta constitui uma base
realista, reprodutível e extensível para sistemas de estufa inteligente.

**Palavras-chave:** Internet das Coisas. Agricultura de precisão. Estufa inteligente.
Pré-processamento de dados. Séries temporais. Simulação.

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

::: {custom-style="Capa"}
**ABSTRACT**
:::

This report presents the development and evaluation of a fully simulated Internet of Things
(IoT) system for environmental monitoring and irrigation automation in a smart greenhouse.
The solution covers the entire sensor-data life cycle — acquisition, communication,
pre-processing, storage, integration, and visualization — without physical hardware: the
data emerges from a faithful instrumentation simulation in which each sensor degrades the
true physical state with noise, bias, drift, quantization, gaps, and faults, in a fully
reproducible way (fixed seed). The system was implemented as a Python monorepo organized in
edge, fog, and cloud layers, integrating the MQTT protocol, the InfluxDB time-series
database, a FastAPI REST API, and Grafana dashboards. The analytical core is a four-stage
pre-processing pipeline: physical-range validation, outlier detection with the Hampel
filter, imputation by temporal interpolation, and noise filtering with moving average and
Kalman filter. Over a 24-hour dataset, the processing corrected 1086 points, eliminated
missing data, and reduced the error against the true signal (RMSE) by up to 91%, making the
automatic irrigation decision reliable. The proposed edge–fog–cloud architecture
constitutes a realistic, reproducible, and extensible foundation for smart-greenhouse
systems.

**Keywords:** Internet of Things. Precision agriculture. Smart greenhouse. Data
pre-processing. Time series. Simulation.

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```
