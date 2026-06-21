# Evidências do pré-processamento — Estufa Inteligente

Dados simulados de forma reprodutível (semente=42, n=1440 amostras, 1/min ≈ 24 h).

O pipeline aplica, nesta ordem: **validação** de faixa física, **detecção de outliers** (filtro de Hampel), **imputação** por interpolação temporal e **filtragem de ruído** (média móvel).

```mermaid
flowchart LR
    RAW["Dados brutos"] --> V["1. Validação"]
    V --> O["2. Outliers (Hampel)"]
    O --> I["3. Imputação"]
    I --> F["4. Filtragem"]
    F --> CLEAN["Dados tratados"]
```

## 1. Impacto quantitativo por variável

| Variável | Faltantes (antes) | Fora de faixa | Outliers | Faltantes (depois) | Desvio-padrão antes | Desvio-padrão depois | Redução |
|---|---:|---:|---:|---:|---:|---:|---:|
| Temperatura do ar | 75 | 0 | 90 | 0 | 5.65 | 4.95 | 12.5% |
| Umidade relativa do ar | 61 | 5 | 84 | 0 | 9.55 | 9.03 | 5.4% |
| Umidade do solo | 64 | 0 | 97 | 0 | 10.04 | 9.38 | 6.5% |
| Temperatura do solo | 63 | 0 | 77 | 0 | 3.15 | 2.47 | 21.4% |
| Luminosidade | 54 | 352 | 64 | 0 | 32939.52 | 32324.02 | 1.9% |

**Total de pontos corrigidos:** 1086 (lacunas + valores fora de faixa + outliers).

## 2. Aproximação ao sinal verdadeiro (RMSE vs. ground truth)

| Variável | RMSE bruto | RMSE tratado | Melhora |
|---|---:|---:|---:|
| Temperatura do ar | 2.63 | 0.34 | 87.1% |
| Umidade relativa do ar | 3.26 | 0.92 | 71.6% |
| Umidade do solo | 3.51 | 0.72 | 79.4% |
| Temperatura do solo | 1.93 | 0.17 | 91.1% |
| Luminosidade | 2066.68 | 1079.76 | 47.8% |

## 3. Arquivos gerados

- `dados_brutos.csv` / `dados_tratados.csv` — amostra antes/depois.
- `comparacao_geral.png` — todas as variáveis (bruto vs. tratado).
- `umidade_solo.png` — variável de decisão da irrigação.
