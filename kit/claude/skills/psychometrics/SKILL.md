---
name: psychometrics
description: "Psychometric analysis with R: IRT (mirt, TAM, eRm), CTT (psych, CTT), CAT (catR), G-theory (gtheory, lme4), DIF (difR), equating (equateIRT), factor analysis (lavaan)."
user-invocable: true
argument-hint: "[kind of analysis] [data file]"
allowed-tools: ["Bash", "Read", "Write", "Edit"]
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Psychometrics

## When to run

- At the user's request, for psychometric analysis of items or tests.
- Delegated by the coordinator to the data and measurement agent.

## Requirements

R with `Rscript` on `PATH` (check: `Rscript --version`), and the packages the analysis needs.

## Packages

| Area | Package | Models / functions | Use |
|---|---|---|---|
| IRT | `mirt` | 1PL, 2PL, 3PL, GRM, PCM, GPCM, NRM, MIRT | calibration, ICC, TIF, IIF, factor scores |
| IRT | `TAM` | Rasch, 1PL, 2PL, PCM, multifaceted | marginal ML, WLE, plausible values |
| IRT | `eRm` | Rasch, RSM, PCM | CML estimation, person-item maps, Wald tests |
| CTT | `psych` | `alpha`, `omega`, factor analysis | reliability, EFA |
| CTT | `CTT` | `itemAnalysis`, distractor analysis | classical item analysis |
| CAT | `catR` | `nextItem`, simulation, stopping rules | CAT simulation, item selection, exposure control |
| G-theory | `gtheory`, `lme4` | `gstudy`, `dstudy`, `lmer` | variance components, Ep2 and Phi |
| DIF | `difR` | MH, logistic, Lord, Raju, SIBTEST | DIF detection by several methods |
| Equating | `equateIRT` | linking coefficients | IRT equating between forms |
| CFA / SEM | `lavaan` | `cfa`, `sem` | model fit indices |

## Typical workflow

```r
library(mirt); library(psych)
data <- read.csv("path/to/data.csv")
str(data); summary(data)
print(psych::alpha(data))                       # CTT first
model <- mirt(data, 1, itemtype = "2PL")        # then IRT
coef(model, simplify = TRUE)
M2(model)                                        # model fit
itemplot(model, item = 1, type = "trace")        # ICC
```

Then figures (item-person map, ICC, TIF), and export to the path the request names:
`YYYY-MM-DD_psychometrics_<descriptor>.csv|html|png`.

## Rules

1. Always report fit indices with IRT (M2, RMSEA, SRMSR, TLI, CFI).
2. Always report reliability (alpha, omega, or the IRT coefficient).
3. Publication-grade figures (300 DPI).
4. Interpret against the AERA/APA/NCME Standards.
5. Flag automatically when alpha < 0.70 or model fit is inadequate.
6. Examinee data are personal data: work on pseudonymised extracts, and keep any
   re-identification key where the source data live, never in the working folder.

## Log

```bash
python3 tools/store.py log-activity --actor <agent-slug> --action psychometric_analysis \
  --entity-type deliverable --summary "<kind of analysis>; items=<N>; respondents=<N>"
```
