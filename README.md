 # triage-dvwa

Pipeline de agentes que **escanea tu fork de DVWA, prioriza, propone la corrección y abre el PR**, con una persona aprobando los dos pasos críticos. TP de *Taller de Seguridad Informática* (FIUBA). La especificación original está en [SPEC.md](./SPEC.md).

## Qué hace

| # | Paso | Quién | Qué hacemos |
|---|------|-------|-------------|
| **Etapa 1: Análisis** ||||
| 1 | Leer el repo | Código | Descargamos el fork desde GitHub (tarball de la rama base) |
| 2 | Detectar | Código | Semgrep, con las reglas de [rules/](rules/), busca entrada del usuario que llega a una consulta SQL (CWE-89) o a un comando del sistema (CWE-78) |
| 3 | Triage | Agente | Por hallazgo: ¿es real?, cómo se explota, confianza |
| 4 | Aprobación 1 | Persona | Elegís qué hallazgos corregir |
| **Etapa 2: Remediación** (por cada hallazgo elegido) ||||
| 5 | Proponer corrección | Agente | Reescribe el archivo; el diff lo calculamos nosotros |
| 6 | Revisar | Agente | Segunda opinión sobre el diff (solo recomienda) |
| 7 | Re-escanear | Código | Semgrep sobre el archivo corregido: la regla tiene que desaparecer |
| 8 | Aprobación 2 | Persona | Aprobar, pedir cambios con un comentario (vuelve al paso 5) o rechazar |
| 9 | Abrir el PR | Agente + Código | El agente redacta el texto; el código crea la rama, el commit y el PR |

La validación es **estática**: re-escaneo, más `php -l` si PHP está instalado. Los exploits no se reproducen. Nadie hace merge automático: el merge lo hace una persona en GitHub.

## Setup

**1. GitHub**
- Hacé un fork de [digininja/DVWA](https://github.com/digininja/DVWA).
- Creá un *fine-grained personal access token* con acceso **solo al fork** y estos permisos: **Contents: Read and write** y **Pull requests: Read and write**. Metadata se agrega solo.
- Opcional: Issues R/W, para la etiqueta `ai-proposed`. Los forks traen Issues deshabilitado.

**2. `.env`** (copiá [.env.example](.env.example)). Va en la raíz y está en `.gitignore`.
```
OPENAI_API_KEY=...
GITHUB_TOKEN=...
GITHUB_REPO=tu-usuario/DVWA
GITHUB_BASE_BRANCH=master
```
Sin `GITHUB_TOKEN` igual podés analizar y corregir; solo el paso 9 falla. El backend lee `.env` al arrancar, así que **reinicialo después de editarlo**.

**3. Dependencias** (en WSL)
```bash
python3 -m venv .venv && .venv/bin/pip install -r api/requirements.txt
cd web && npm install        # Node >= 18 (con nvm: nvm use 20)
```

**4. Correr**
```bash
bash dev.sh      # backend en :8000, UI en http://localhost:3100
```

## Código

```
api/
  pipeline.py   el caso de uso de arriba a abajo (empezá por acá)
  agents.py     los 4 agentes: triage, fix, review, write_pr
  prompts/      el texto de cada agente (.md)
  scanner.py    Semgrep: scan y rescan
  github.py     descargar el repo, crear la rama, commitear y abrir el PR
  main.py       endpoints HTTP que usa la UI
  config.py     variables de .env
rules/          reglas Semgrep propias
web/            Next.js: app/runs/[id]/page.tsx arma las dos etapas con components/
```

## Desvíos respecto de SPEC.md

- **PAT en lugar de GitHub App.** Es más simple de configurar. Restringilo al fork.
- **Sin LangGraph.** El pipeline es una función async y las aprobaciones pausan con un `asyncio.Future`.
- **Sin persistencia.** Las corridas viven en memoria y se pierden si se reinicia el backend.
- **Polling cada 1 s** en lugar de SSE.
- **Pendiente para el final:** auditoría de costo, tokens y tiempos; métricas; webhook de merge y re-escaneo de la rama principal; las demás clases de vulnerabilidad (XSS, command injection, FI, upload, CSRF, brute force).
