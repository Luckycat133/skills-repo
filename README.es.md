# Agent Skills Setup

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
- **40 perfiles integrados, 90 referencias de productos y 3 primitivas genéricas**:
  Ejecuta `inspect --list-profiles` para listar los 40 perfiles declarativos integrados
  (incluidos Claude Code, Cursor, Codex, VS Code, Copilot CLI, Gemini CLI, Antigravity,
  Windsurf, Cline, Kilo Code, Zed, OpenCode, Kiro, Junie, TRAE, Qoder, CodeBuddy y más).
  El [catálogo de productos](skills/agent-skills-setup/references/products.md) enruta 90
  guías independientes por producto (+ 25 subarchivos por categoría), y las primitivas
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
([**`v0.11.4`**](https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4)).
Comprueba siempre el SHA completo contra el registro oficial de GitHub Releases antes de copiar el Skill:

```bash
git clone --depth 1 --branch v0.11.4 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.4 &&
  test "$(git -C /tmp/skills-repo-v0.11.4 rev-parse HEAD)" = "c9e6bfd93f58baf9275afd354c3fe6d2ec482476" &&
  cp -R /tmp/skills-repo-v0.11.4/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.4
```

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
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target claude-code,codex --workspace . --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target vscode --workspace . --redact-secrets --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex --output ~/context-transfer
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same
```

Para clientes fuera de los 40 perfiles integrados, combina las 3 primitivas genéricas:
`sync-skills`, `patch-mcp` y `copy-files` (ejecuta `migrate_context.py --help` para ver
todas las opciones y los códigos de salida `0`/`2`/`3`).

## Validación y estado actual

```bash
bash validate-all.sh
```

- **Versión de origen**: `0.11.4` ([GitHub Release `v0.11.4`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4),
  commit `c9e6bfd93f58baf9275afd354c3fe6d2ec482476`). Comprueba la etiqueta, el SHA de
  commit y `SHA256SUMS` en GitHub Releases antes de instalar.
- **Novedades de `0.11.4` frente a `v0.11.1`**: 40 perfiles declarativos integrados, 90
  guías independientes por producto (+ 25 subarchivos por categoría), equivalencia
  bidireccional/triple `Antigravity <-> Claude Code <-> Codex`, verificación de ACL
  privadas en Windows, escrituras atómicas de configuración y respaldos, preservación de
  reglas nativas distintas que comparten nombre normalizado, nombres portables para
  instrucciones y publicación atómica de carpetas de transferencia entre equipos (sin
  paquetes parciales ante fallos).
- **Límite de evidencia**: Consulta [docs/validation-status.md](docs/validation-status.md)
  para distinguir lo verificado localmente (pruebas de contrato, casos extremos, canary de
  cero fugas, CLI de extremo a extremo y empaquetado reproducible `package_skill.py`) de
  las pruebas pendientes en IDE nativos reales (`evals/client-matrix.json`, actualmente `not-run`).

[Contribuir](CONTRIBUTING.md) · [Seguridad](SECURITY.md) · [Soporte](SUPPORT.md) · [Historial de cambios](CHANGELOG.md) · [Licencia (MIT)](LICENSE)
