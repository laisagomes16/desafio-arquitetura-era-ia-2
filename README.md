# Assistente da Vereda RH: resposta a seis incidentes

Este commit é a baseline (`v1-baseline`): `app/` é o do repositório base, e a suíte registra os seis incidentes falhando.

```bash
docker compose down -v
cp .env.example .env
docker compose up -d --build --wait
python evals/suite.py
```

A suíte usa só a biblioteca padrão do Python 3 e grava o relatório em `evals/reports/`. O relatório desta versão está em `evals/baselines/v1-baseline.json`.

Diagnóstico de cada incidente: [docs/incidents/](docs/incidents/).
