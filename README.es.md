# Agent Skills Setup

[![CI](https://github.com/Luckycat133/skills-repo/actions/workflows/validate.yml/badge.svg)](https://github.com/Luckycat133/skills-repo/actions/workflows/validate.yml)
[![CodeQL](https://github.com/Luckycat133/skills-repo/actions/workflows/codeql.yml/badge.svg)](https://github.com/Luckycat133/skills-repo/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/Luckycat133/skills-repo)](https://github.com/Luckycat133/skills-repo/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.11+ stdlib](https://img.shields.io/badge/Python-3.11%2B%20stdlib%20only-3776ab.svg)](skills/agent-skills-setup/scripts/migrate_context.py)
[![ClawHub](https://img.shields.io/badge/ClawHub-agent--skills--setup-0ea5e9.svg)](https://clawhub.ai/luckycat133/agent-skills-setup)

<p align="center">
  <img src="docs/assets/demo.gif" alt="agent-skills-setup v0.16.0 live terminal demo: read-only security doctor, zero-leak HMAC diff, and redacted full-file migration in under 300ms total" width="880" />
</p>


[English](README.md) · [中文](README.zh-CN.md) · [日本語](README.ja-JP.md)

`agent-skills-setup` es un [Agent Skill](https://agentskills.io/specification) portátil
para agentes de programación existentes. Permite migrar, convertir, sincronizar o
transferir reglas/instrucciones, Agent Skills, servidores MCP, prompts, comandos slash,
flujos de trabajo (workflows), agentes personalizados, hooks, memoria escrita por el
usuario y claves API / `.env` entre IDE, CLI y ordenadores **sin exponer valores
secretos en el contexto del modelo (LLM)**.

## Qué migra vs. Qué nunca toca

| Migra / Transfiere (bajo alcance explícito) | Siempre excluido (nunca se copia) |
| --- | --- |
| Reglas e instrucciones (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules`, etc.), Agent Skills (carpetas `SKILL.md`), servidores MCP (`JSON`/`JSONC`/`TOML`), prompts, comandos slash, workflows, agentes personalizados, hooks (`agent_handoff` inactivo por defecto), memoria escrita por el usuario, ajustes portables y secretos `.env*` / MCP (fuera de banda o `--redact-secrets`) | Historiales y transcripciones de chat, bases de datos SQLite/LevelDB, índices vectoriales, cachés, cookies OAuth/de sesión, permisos/concesiones de confianza y enlaces simbólicos rotos |

## Arquitectura y diseño sin fugas en el contexto

- **Agent-First + script estándar sin dependencias**: Distribuye instrucciones concisas
  (`SKILL.md`), referencias bajo demanda (`references/`), plantillas (`assets/`) y un
  único script en librería estándar de Python 3.11+
  (`skills/agent-skills-setup/scripts/migrate_context.py`, con metadatos PEP 723). Sin
  motor propietario `.acb`, servicio de firmas, base SQLite, demonio en segundo plano,
  instalador automático ni telemetría.
- **Transferencia de secretos fuera de banda (POSIX `0700`/`0600` y ACL privadas en Windows)**:
  Por defecto, `migrate_context.py` mueve claves API, `env`/`headers` de MCP y archivos
  `.env*` disco a disco usando directorios `0700` y archivos `0600` en POSIX, y verifica
  ACL privadas en Windows antes de escribir (rechazando destinos compartidos con
  `unsafe_windows_acl`). Bloquea escrituras silenciosas de secretos en archivos rastreados
  por Git, imprime **únicamente** nombres de variables, `has_secrets` y prefijos
  `sha256[:8]` en `stdout` / `MIGRATION.md`, y admite `--redact-secrets` para escribir
  marcadores de variables de entorno en su lugar.
- **45 perfiles integrados, 91 referencias de productos y 3 primitivas genéricas**:
  Ejecuta `inspect --list-profiles` para listar los 45 perfiles declarativos integrados
  (incluidos Claude Code, Cursor, Codex, VS Code, Copilot CLI, Gemini CLI, Antigravity,
  Windsurf, Cline, Kilo Code, Zed, OpenCode, Kiro, Junie, TRAE, Qoder, CodeBuddy,
  GitLab Duo, Rovo Dev, Blackbox, Replit, Zencoder y más).
  El [catálogo de productos](skills/agent-skills-setup/references/products.md) enruta 91 guías independientes por producto (+ 25 subarchivos por categoría, todas revisadas el `2026-12-19` con investigación por IDE y revisión independiente, incluyendo `deepseek-harness`), y las primitivas
  `sync-skills`, `patch-mcp` y `copy-files` cubren cualquier otro cliente. **Estar
  catalogado o integrado no equivale a certificación en tiempo de ejecución de un IDE nativo.**
- **Copia completa por defecto y cero directorios residuales**: Copia archivos y carpetas
  completos por valor (nunca crea enlaces simbólicos salvo petición explícita), respeta
  estrictamente `--source`/`--target`/`--profiles`, no crea copias de seguridad por
  defecto ni carpetas `.migration-review/` (usa `--backup-dir <dir>` si deseas respaldos
  privados antes de sobrescribir) y devuelve elementos `agent_handoff` en el JSON de
  `stdout` para hooks y ajustes con pérdida (los hooks compatibles solo se activan con
  `--activate-hooks` explícito).

## Instalación

Copia **únicamente** `skills/agent-skills-setup/` al directorio oficial de Skills de tu
agente anfitrión (por ejemplo `.claude/skills/agent-skills-setup`,
`.cursor/skills/agent-skills-setup` o `.agents/skills/agent-skills-setup`). Las carpetas
`dev/`, `evals/`, `docs/` y `tests/` son solo para el mantenimiento del repositorio.

El siguiente ejemplo instala la última versión estable publicada
([GitHub Release `v0.19.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0)).
Comprueba siempre el SHA completo contra el registro oficial de GitHub Releases antes de copiar el Skill:

```bash
git clone --depth 1 --branch v0.19.0 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.19.0 &&
  test "$(git -C /tmp/skills-repo-v0.19.0 rev-parse HEAD)" = "11dcc5e576e63d260fd4e77d3419ab606e7bd017" &&
  cp -R /tmp/skills-repo-v0.19.0/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.19.0
```

**Alternativa para Windows / ZIP de lanzamiento**: Descarga `agent-skills-setup-0.19.0.zip`
y `SHA256SUMS` desde [GitHub Release `v0.19.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0),
comprueba el hash con `Get-FileHash -Algorithm SHA256` (PowerShell) o `sha256sum -c`, y
extrae `agent-skills-setup/` en el directorio de Skills de tu cliente.

Sustituye `.agents/skills/agent-skills-setup` por la ruta de Skills de tu cliente (por
ejemplo `~/.claude/skills/agent-skills-setup` o `.cursor/skills/agent-skills-setup`).

## Uso

### Prompts en una sola frase (mediante tu agente anfitrión)

- *"Migra todas mis reglas de Cursor, Skills y servidores MCP (incluidas las claves API) en este repositorio a Claude Code y Codex."*
- *"Migra mis servidores MCP de Cursor a VS Code, reemplazando todos los secretos por marcadores de entorno."*
- *"Voy a cambiar de ordenador: exporta todas mis configuraciones y claves de herramientas de programación IA a `~/context-transfer`."*
- *"Restaura `~/context-transfer` en este nuevo ordenador."*

### Uso directo por CLI (`migrate_context.py`)

Usa `--dry-run` para previsualizar cualquier operación sin escribir en disco:

```bash
python3 skills/agent-skills-setup/scripts/migrate_context.py inspect --list-profiles
python3 skills/agent-skills-setup/scripts/migrate_context.py inspect --workspace . --profiles cursor,claude-code,codex --summary
python3 skills/agent-skills-setup/scripts/migrate_context.py diff --source cursor --target claude-code,codex --workspace . --summary
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target claude-code,codex --workspace . --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target vscode --workspace . --redact-secrets --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex --output ~/context-transfer
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same --categories skills,mcp --dry-run
```

Hay 10 subcomandos CLI (`inspect`, `list-profiles`, `diff`, `doctor`, `migrate`, `export-device`, `import-device`,
`patch-mcp`, `sync-skills`, `copy-files`). Para clientes fuera de los 55 perfiles
integrados, combina las 3 primitivas genéricas: `sync-skills`, `patch-mcp` y
`copy-files` (ejecuta `migrate_context.py --help` para ver todas las opciones y los
códigos de salida `0`/`2`/`3`).

## Solución de problemas y rechazos de seguridad

| Síntoma / Código | Causa y solución segura |
| --- | --- |
| Salida `2`: rechazo de secreto rastreado en Git | El archivo destino está rastreado en Git. Usa `--redact-secrets`, cambia a `--scope user` o aplica `git rm --cached` + `.gitignore` (`--allow-git-tracked-secrets` solo si es intencional). |
| Salida `2`: `unsafe_windows_acl` | El directorio o archivo destino en Windows permite acceso compartido. Usa un directorio privado del usuario o restringe ACL (`icacls <dir> /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F"`). |
| Hooks devueltos como `agent_handoff` | Los hooks ejecutables permanecen inactivos por defecto. Revisa los hooks de origen y vuelve a ejecutar con `--activate-hooks` en destinos compatibles. |
| Python `< 3.11` (p. ej., `/usr/bin/python3` 3.9 en macOS) | `migrate_context.py` requiere Python 3.11+ (`tomllib`). Ejecuta con `uv run --python 3.12 python ...` o instala `python@3.12` vía Homebrew. |
| Restaurar solo categorías concretas de un respaldo | Usa `--categories skills,mcp` (u otras como `rules`, `agents`, `commands`, `workflows`, `hooks`, `memory`, `settings`, `secrets`) en `import-device`. |

## Validación y estado actual

```bash
bash validate-all.sh
```

- **Novedades de `0.17.0`**: Añade empaquetado sin dependencias `pyproject.toml` (CLI de 1 comando con `uvx`) y hook nativo [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml); añade detección `remote_shell_pipe` (`curl|sh`, `wget|bash`, `iwr|iex`), `--fail-on {error,warning}`, `--ignore-code` y líneas base sin secretos (`--write-baseline`/`--baseline` y soporte en `action.yml`), además de evitar falsos positivos en archivos de código como `src/auth.ts`.
- **Novedades de `0.19.0`**: Corrige falsos positivos de `@import` en `CLAUDE.md` dentro de bloques/fragmentos de código mediante un escáner CommonMark en tiempo lineal; añade archivos únicos `.tar.gz` y cifrado OpenSSL PBKDF2 AES-256-CBC `.tar.gz.enc` (`--archive`, `--encrypt-passphrase-*`, `--expected-sha256`, `--decrypt-passphrase-*`) con protección anti-tar-slip y anti-gzip-bomb, instantáneas automáticas previas a la importación (`--pre-backup-dir`) y descriptores sin secretos (`--handoff-prompt` / `HANDOFF-PROMPT.md`).
- **Novedades de `0.18.0`**: Corrige 3 desajustes reales detectados en VM Ubuntu 24.04 ARM64 frente a 10 CLI reales (clave plana `"amp.mcpServers"`, sintaxis `{env:VAR}` en OpenCode y tablas `[[mcp_servers]]` en Mistral Vibe), registra 10 filas verificadas en `evals/client-matrix.json` (81 filas siguen en `not-run`), añade instalación por Homebrew Tap (`brew install luckycat133/tap/agent-skills-setup`) y flujo OIDC de PyPI (`.github/workflows/publish.yml`).
- **Versión publicada**: `0.19.0` ([GitHub Release `v0.19.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0),
  commit `11dcc5e576e63d260fd4e77d3419ab606e7bd017`). Comprueba la etiqueta, el SHA de
  commit y `SHA256SUMS` en GitHub Releases antes de instalar.
- **Novedades de `0.16.0`**: Salida legible `--format pretty` (tiempos en ms y color ANSI), `--format markdown` y `doctor --format sarif` (SARIF 2.1.0 para GitHub Code Scanning); auditorías de cadena de suministro e inyección oculta (`hidden_unicode_text` y `unpinned_package_exec`); GitHub Action compuesta ([`action.yml`](action.yml)); y demo animada real (`docs/assets/demo.gif`).
- **Añadido en `0.15.1`**: Detección deduplicada de `malformed_config` en archivos de configuración y hooks auditados por `doctor`, redacción JSON de credenciales en URL/encabezados con permisos `0600`/`0700` preservados para `plugin_file` y `claude_plugin_registry` bajo `--redact-secrets`, y descripción de activación optimizada en `SKILL.md` (100% precisión y exhaustividad en 20 consultas).
- **Añadido en `0.15.0`**: Huellas de secretos con `HMAC-SHA256[:8]` efímero por ejecución (evita ataques de adivinación offline sobre secretos de baja entropía), validación estricta `SUBKIND_OWNER_PROFILE` al importar para impedir escritura cruzada entre IDEs, detección/redacción/`0600`/rechazo Git en manifiestos y registros de plugins, y auditoría `doctor` de permisos peligrosos y hooks.
- **Novedades de `0.14.3`**: Huella de deriva MCP y `.env` completa sin fugas en `diff` (`command`, `args`, `url`, `cwd`, resúmenes por clave de `env`/`headers`, `disabled`, timeouts, `tool_allow`/`tool_deny` y resumen `.env`) para detectar cualquier cambio de endpoint, comando o restricción de herramientas.
- **Novedades de `0.14.2`**: Aislamiento estricto de ámbito `project` frente a `user` al importar (impide que paquetes manipulados con ámbito `project` escriban ajustes globales o registros de plugins de Antigravity, registros de plugins de Claude, scripts, sidecars o memoria de usuario), listas blancas de nombres para ajustes/registros de Claude y limpieza de claves sensibles al importar registros de plugins de Antigravity.
- **Novedades de `0.14.1`**: Descripción de disparo optimizada en `SKILL.md` (`doctor`/`diff` y límites negativos, validada con evaluación ciega de 20 consultas), lista blanca estricta de 4 archivos en `manifests` de Antigravity, puerta `--activate-hooks` para `hooks.json` en plugins y detección de secretos `KEY=...` con permisos privados `0700` en scripts auxiliares.
- **Novedades de `0.14.0`**: Defensa en profundidad al importar (elimina claves no portables de `hooks`/`permissions`/`bypassPermissions` durante `import-device` / `migrate`), nuevo subcomando `doctor` de solo lectura y cero fugas (`--summary`, `--fail-on-issues` con salida `4`), `list-profiles` de primer nivel, eliminación de ejemplos `npx -y` sin versión fijada y reparación de todos los enlaces oficiales rotos (`0` rotos en 116 documentos).
- **Novedades de `0.13.0`**: Nuevo subcomando `diff` de solo lectura y cero fugas (`--summary`, `--fail-on-drift` con salida `3`), **55 perfiles integrados** (`+openclaw`, `hermes`, `trae-work`, `jetbrains-ai`, `ona`, `codebuff`, `amazon-q`, `firebase-studio`, `ibm-bob`, `letta-code`), vista previa de mapeo de eventos Hooks entre Claude Code / Cursor / Antigravity / Kiro (inactivo por defecto) y comprobación semanal de enlaces oficiales (`docs-freshness.yml` + `scripts/check_doc_links.py`).
- **Límite de evidencia**: Consulta [docs/validation-status.md](docs/validation-status.md)
  para distinguir el CI multiplataforma verificado (Ubuntu, macOS-26, Windows + CodeQL) y
  las pruebas deterministas locales (contrato, casos extremos, canary de cero fugas, CLI y
  empaquetado reproducible) de las pruebas pendientes en IDE nativos reales
  (`evals/client-matrix.json`, 91 filas actualmente `not-run`).

[Contribuir](CONTRIBUTING.md) · [Seguridad](SECURITY.md) · [Soporte](SUPPORT.md) · [Historial de cambios](CHANGELOG.md) · [Licencia (MIT)](LICENSE)
