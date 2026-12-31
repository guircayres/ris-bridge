# Search Strategies (Example Dataset)

Topic: **Inequities in access to primary health care in Brazil** (*Inequidades no acesso à atenção primária no Brasil*).

## 1. PubMed (`[Mesh]` + `[tiab]`)

```text
(
  "Health Inequities"[Mesh] OR "Healthcare Disparities"[Mesh] OR "Health Equity"[Mesh] OR
  "health inequit*"[tiab] OR "health inequalit*"[tiab] OR "healthcare disparit*"[tiab] OR "health care disparit*"[tiab] OR "health equit*"[tiab] OR inequit*[tiab] OR inequalit*[tiab] OR disparit*[tiab]
)
AND
(
  "Health Services Accessibility"[Mesh] OR "Access to Primary Care"[Mesh] OR
  "health services accessibility"[tiab] OR "access to health"[tiab] OR "healthcare access"[tiab] OR "health care access"[tiab] OR "access to care"[tiab] OR "access barrier*"[tiab] OR accessibility[tiab]
)
AND
(
  "Primary Health Care"[Mesh] OR
  "primary health care"[tiab] OR "primary healthcare"[tiab] OR "primary care"[tiab] OR "family health strategy"[tiab] OR "basic health care"[tiab]
)
AND
(
  "Brazil"[Mesh] OR Brazil*[tiab] OR Brasil*[tiab] OR "Unified Health System"[tiab] OR "SUS"[tiab]
)
```

## 2. LILACS via BVS Regional Portal (`mh:` + `tw:`)

```text
(
  (
    (
      mh:("Iniquidades em Saúde" OR "Disparidades em Assistência à Saúde" OR "Equidade em Saúde") OR
      tw:("iniquidade*" OR "desigualdade* em saúde" OR "disparidade*" OR "equidade em saúde")
    )
    AND
    (
      mh:("Acesso aos Serviços de Saúde" OR "Acesso à Atenção Primária" OR "Barreiras ao Acesso aos Cuidados de Saúde") OR
      tw:("acesso aos serviços" OR "acesso à saúde" OR "acessibilidade" OR "barreira* de acesso" OR "barreiras ao acesso")
    )
  )
  OR
  mh:("Equidade no Acesso aos Serviços de Saúde")
)
AND
(
  mh:("Atenção Primária à Saúde" OR "Estratégia Saúde da Família") OR
  tw:("atenção primária" OR "atenção básica" OR "estratégia saúde da família" OR "saúde da família" OR "APS")
)
AND
(
  mh:("Brasil" OR "Sistema Único de Saúde") OR
  tw:("Brasil" OR "Brazil" OR "brasileir*" OR "Sistema Único de Saúde" OR "SUS")
)
AND
(db:("LILACS"))
```

## 3. SciELO (`search.scielo.org`, PT/EN/ES)

```text
(
  "iniquidades em saúde" OR "inequidades em saúde" OR "desigualdades em saúde" OR "disparidades em assistência à saúde" OR "equidade no acesso" OR "equidade em saúde" OR
  "health inequities" OR "health inequalities" OR "healthcare disparities" OR "health equity" OR
  "inequidades en salud" OR "desigualdades en salud" OR "equidad en el acceso"
)
AND
(
  "acesso aos serviços de saúde" OR "acesso à atenção primária" OR "barreiras de acesso" OR "barreiras ao acesso" OR "acessibilidade" OR
  "health services accessibility" OR "access to primary care" OR "healthcare access" OR "access barriers" OR
  "accesibilidad a los servicios de salud" OR "acceso a la atención primaria"
)
AND
(
  "atenção primária à saúde" OR "atenção primária" OR "atenção básica" OR "estratégia saúde da família" OR
  "primary health care" OR "primary care" OR "family health strategy" OR
  "atención primaria de salud" OR "atención primaria"
)
AND
(
  "Brasil" OR "Brazil" OR "brasileir*" OR "Sistema Único de Saúde" OR "Unified Health System" OR "SUS"
)
```

## 4. Scopus (`TITLE-ABS-KEY`)

```text
TITLE-ABS-KEY (
  "health inequit*" OR "health inequalit*" OR "healthcare disparit*" OR "health care disparit*" OR "health equit*" OR "social inequalit*" OR inequit* OR disparit*
)
AND
TITLE-ABS-KEY (
  "health services accessibility" OR "access to primary care" OR "healthcare access" OR "health care access" OR "access to health*" OR "access barrier*" OR "barriers to access" OR accessibility
)
AND
TITLE-ABS-KEY (
  "primary health care" OR "primary healthcare" OR "primary care" OR "family health strategy" OR "basic health care"
)
AND
TITLE-ABS-KEY (
  brazil* OR brasil* OR "Unified Health System" OR "SUS"
)
```
