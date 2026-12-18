---
name: biostats
description: "Biostatistical analysis with R: survival analysis, meta-analysis, ROC/AUC, epidemiology, mixed models, publication-grade figures."
user-invocable: true
argument-hint: "[kind of analysis] [data file]"
allowed-tools: ["Bash", "Read", "Write", "Edit"]
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Biostats

## When to run

- At the user's request, for statistical analysis of clinical or research data.
- Delegated by the coordinator to the research or data agent.

## Requirements

R with `Rscript` on `PATH` (check: `Rscript --version`), and the packages below. Install only
what the analysis needs.

## Packages

| Area | Package | Functions | Use |
|---|---|---|---|
| Survival | `survival` | `Surv`, `coxph`, `survfit`, `survdiff` | Kaplan-Meier, Cox regression, log-rank |
| Meta-analysis | `meta` | `metabin`, `metacont`, `metagen`, `forest`, `funnel` | fixed/random effects, forest and funnel plots, trim-and-fill |
| Diagnostic accuracy | `pROC` | `roc`, `auc`, `ci.auc`, `coords`, `ggroc` | ROC curves, AUC with 95 % CI, optimal cut-offs, curve comparison |
| Epidemiology | `epiR` | `epi.tests`, `epi.2by2`, `epi.prev` | sensitivity, specificity, LR+, LR-, NNT, NNH, adjusted prevalence |
| Mixed models | `lme4` | `lmer`, `glmer` | LMM and GLMM for hierarchical or longitudinal data |
| Figures | `ggplot2`, `plotly` | `ggplot`, `ggplotly` | publication figures; interactive ones for dashboards |
| Data | `tidyverse` | `dplyr`, `tidyr`, `readr` | cleaning and transformation |

## Typical workflow

### 1 -- Load and explore
```r
library(tidyverse)
data <- read_csv("path/to/data.csv")
glimpse(data); summary(data)
# missing values, outliers, distributions
```

### 2 -- Analyse, by study type

**Diagnostic study**
```r
library(pROC)
roc_obj <- roc(data$outcome, data$predictor)
auc(roc_obj); ci.auc(roc_obj)
coords(roc_obj, "best", ret = c("threshold", "sensitivity", "specificity"))
```

**Survival**
```r
library(survival)
fit <- survfit(Surv(time, event) ~ group, data = data)
survdiff(Surv(time, event) ~ group, data = data)
summary(coxph(Surv(time, event) ~ group + age + sex, data = data))
```

**Meta-analysis**
```r
library(meta)
m <- metabin(event.e, n.e, event.c, n.c, studlab = study, data = data, sm = "OR")
forest(m); funnel(m); metabias(m)
```

### 3 -- Figures
Clean theme, clear labels, confidence intervals where they apply.

### 4 -- Export, to the path the request names
- `YYYY-MM-DD_biostats_<descriptor>.csv` (processed data)
- `YYYY-MM-DD_biostats_<descriptor>.html` (report)
- `YYYY-MM-DD_biostats_<descriptor>.png` (figures, 300 DPI)

## Rules

1. Always report 95 % confidence intervals with point estimates.
2. Always report effect sizes (Cohen's d, OR, HR, RR), not only p-values.
3. Follow the reporting guideline for the design: CONSORT, STROBE, STARD, PRISMA.
4. Publication-grade figures (300 DPI).
5. Check model assumptions (normality, homoscedasticity, proportional hazards).
6. Flag automatically when n < 30 per group or power < 80 %.
7. Identifiable patient data never enter the working folder: work on de-identified extracts.

## Log

```bash
python3 tools/store.py log-activity --actor <agent-slug> --action biostatistical_analysis \
  --entity-type deliverable --summary "<kind of analysis>; n=<N>; outcome=<...>"
```
