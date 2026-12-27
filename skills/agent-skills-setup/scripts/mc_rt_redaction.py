from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    BEARER_ENV_RE = ENV_PLACEHOLDER_RE = EXCLUDED_DIR_NAMES = EXCLUDED_FILE_NAMES = EXCLUDED_SUFFIXES = INPUT_PLACEHOLDER_RE = None
    NormalizedMcp = ProfilePaths = SafetyRefusalError = inspect_args_secrets = inspect_url_secrets = is_secret_kv = None
    resolve_profile = toml_key = toml_str = None

import os
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

def render_codex_toml_server_block(srv: NormalizedMcp, redact_secrets: bool, key_path: str = "mcp_servers") -> tuple[str | None, list[str], bool]:
    notes = [f"Excluded non-portable grants: {', '.join(sorted(srv.stripped_grants))}"] if srv.stripped_grants else []
    if srv.knob_only:
        notes.append(f"Deferred knob-only MCP entry '{srv.name}': Codex requires command or url")
        return None, notes, False

    tname = ".".join(toml_key(k) for k in [*split_key_path(key_path), srv.name])
    lines = [f"[{tname}]"]
    url, args = srv.resolved_url_and_args(redact_secrets)
    has_lit = not redact_secrets and bool((srv.url and inspect_url_secrets(srv.url)[1]) or (srv.args and inspect_args_secrets(srv.args)[1]))

    if url:
        lines.append(f"url = {toml_str(url)}")
    else:
        if srv.command:
            lines.append(f"command = {toml_str(srv.command)}")
        if args:
            lines.append(f"args = [{', '.join(toml_str(a) for a in args)}]")
        if srv.cwd:
            lines.append(f"cwd = {toml_str(srv.cwd)}")
    if srv.disabled:
        lines.append("enabled = false")
    for key in ("startup_timeout_sec", "tool_timeout_sec"):
        value = getattr(srv, key)
        if key == "tool_timeout_sec" and value is None:
            value = srv.timeout
        if value is not None:
            if type(value) not in (int, float) or not 0 <= value < float("inf"):
                return None, [f"Invalid {key}"], False
            lines.append(f"{key} = {value}")
    if srv.tool_allow:
        lines.append(f"enabled_tools = [{', '.join(toml_str(x) for x in srv.tool_allow)}]")
    if srv.tool_deny:
        lines.append(f"disabled_tools = [{', '.join(toml_str(x) for x in srv.tool_deny)}]")

    env_vars: list[str] = []
    lit_env: dict[str, str] = {}
    for k, v in srv.env.items():
        if m := ENV_PLACEHOLDER_RE.match(v):
            if m.group(1) != k:
                notes.append(f"env_rename_requires_rebinding: '{srv.name}' maps '{k}' from '${{{m.group(1)}}}'; Codex env_vars only forwards same-named variables")
                return None, notes, False
            env_vars.append(k)
        elif INPUT_PLACEHOLDER_RE.match(v):
            notes.append(f"input_placeholder_requires_rebinding: '{k}' added to env_vars")
            env_vars.append(k)
        elif is_secret_kv(k, v) and redact_secrets:
            env_vars.append(k)
            notes.append(f"Redacted secret '{k}' -> env_vars")
        else:
            lit_env[k] = v
            has_lit = has_lit or is_secret_kv(k, v)
    if env_vars:
        lines.append(f"env_vars = [{', '.join(toml_str(x) for x in dict.fromkeys(env_vars))}]")

    bearer_env: str | None = None
    env_hdrs: dict[str, str] = {}
    lit_hdrs: dict[str, str] = {}
    for hk, hv in srv.headers.items():
        bm, em = BEARER_ENV_RE.match(hv), ENV_PLACEHOLDER_RE.match(hv)
        if hk.lower() == "authorization" and bm:
            bearer_env = bm.group(1)
        elif em:
            env_hdrs[hk] = em.group(1)
        elif redact_secrets:
            ek = srv.header_binding(hk, hv).split("${", 1)[1][:-1]
            if hk.lower() == "authorization" and hv.lower().startswith("bearer "):
                bearer_env = ek
                notes.append(f"Redacted Bearer header -> bearer_token_env_var = {bearer_env}")
            else:
                env_hdrs[hk] = ek
                notes.append(f"Redacted header '{hk}' -> env_http_headers.{hk} = {ek}")
        else:
            lit_hdrs[hk] = hv
            has_lit = True

    if bearer_env:
        lines.append(f"bearer_token_env_var = {toml_str(bearer_env)}")
    if env_hdrs:
        lines.append("env_http_headers = { " + ", ".join(f"{toml_key(k)} = {toml_str(v)}" for k, v in env_hdrs.items()) + " }")
    if lit_hdrs:
        lines.append("http_headers = { " + ", ".join(f"{toml_key(k)} = {toml_str(v)}" for k, v in lit_hdrs.items()) + " }")
    if lit_env:
        lines.extend(["", f"[{tname}.env]"] + [f"{toml_key(k)} = {toml_str(v)}" for k, v in lit_env.items()])
    return "\n".join(lines) + "\n", notes, has_lit


def split_key_path(key_path: str) -> list[str]:
    s = key_path.strip()
    if not s or s == ".":
        return []
    if s.startswith("/"):
        return [p.replace("~1", "/").replace("~0", "~") for p in s.split("/")[1:] if p]
    parts, buf, esc = [], [], False
    for ch in s:
        if esc:
            buf.append(ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ".":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return [p for p in parts if p]


def get_nested_dict(doc: dict[str, Any], parts: list[str]) -> dict[str, Any]:
    cur: Any = doc
    for p in parts:
        if not isinstance(cur, dict) or p not in cur:
            return {}
        cur = cur[p]
    return cur if isinstance(cur, dict) else {}


def set_nested_dict(doc: dict[str, Any], parts: list[str], value: dict[str, Any]) -> None:
    if not parts:
        doc.clear()
        doc.update(value)
        return
    cur = doc
    for p in parts[:-1]:
        if p not in cur or not isinstance(cur[p], dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = value


# --- Declarative Profile Layout & Bounded Discovery ---


_ZED_PROJECT_INSTRUCTIONS = (
    ".rules", ".cursorrules", ".windsurfrules", ".clinerules",
    ".github/copilot-instructions.md", "AGENT.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
)



_PRODUCT_ROOT_ENV_VARS: dict[str, str] = {
    "claude-code": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME", "kimi-code": "KIMI_CODE_HOME",
    "antigravity": "ANTIGRAVITY_SKILLS_DIR", "codebuddy": "CODEBUDDY_CONFIG_DIR",
}

_STATIC_PROFILE_SPECS: dict[str, dict[str, Any]] = {
    "cursor": dict(pdir=".cursor", udir=".cursor", pdoc="AGENTS.md", prules=True, urules=True, pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True, phooks="hooks.json", uhooks="hooks.json", pmcp="mcp.json", umcp="mcp.json", legacy=[("instructions", "project", ".cursorrules")], rule_glob_style="globs_mdc", rule_model_style="desc_mdc", rule_manual_style="manual_skill"),
    "vscode": dict(pdir=".github", udir=".copilot", pdoc=".github/copilot-instructions.md", prules="instructions", pskills=True, uskills=True, pcmds="prompts", pagents=True, phooks=True, pmcp=("ws", ".vscode/mcp.json"), pmcp_key="servers", pmcp_style="vscode", legacy=[("skills", "project", ".agents/skills")], rule_glob_style="apply_to"),
    "copilot-cli": dict(pdir=".github", udir=".copilot", pdoc=".github/copilot-instructions.md", prules="instructions", udoc="copilot-instructions.md", urules="instructions", pskills=True, uskills=True, pagents=True, uagents=True, phooks=True, umcp="mcp-config.json", umcp_style="copilot-cli", legacy=[("skills", "project", ".agents/skills"), ("mcp", "project", ".mcp.json"), ("mcp", "project", ".github/mcp.json")], rule_glob_style="apply_to"),
    "gemini-cli": dict(pdir=".gemini", udir=".gemini", pdoc="GEMINI.md", udoc="GEMINI.md", pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True, phooks="settings.json", uhooks="settings.json", pmcp="settings.json", umcp="settings.json", mcp_style="gemini-cli", legacy=[("skills", "user", ".agents/skills")], hooks_in_settings=True),
    "windsurf": dict(pdir=".windsurf", udir=".codeium/windsurf", pdoc="AGENTS.md", prules=True, udoc="memories/global_rules.md", pskills=True, uskills=True, pworkflows=True, uworkflows=True, umcp="mcp_config.json", umcp_style="windsurf", legacy=[("instructions", "project", ".windsurfrules"), ("instructions", "project", ".devin/rules"), ("mcp", "project", ".devin/mcp_config.json"), ("mcp", "project", ".devin/mcp_config.local.json")], rule_glob_style="trigger_glob", rule_model_style="trigger_model"),
    "kilocode": dict(pdir=".kilo", udir=".kilo", pdoc="AGENTS.md", prules=True, urules=True, pskills=True, uskills=True, pagents=True, uagents=True, pworkflows=True, uworkflows=True, pmcp="mcp.json", umcp="mcp.json", legacy=[("skills", "project", ".kilocode/skills"), ("instructions", "project", ".kilocode/rules"), ("mcp", "project", ".kilocode/mcp.json")]),
    "zed": dict(pdir=".zed", udir=".config/zed", pdoc="AGENTS.md", udoc="AGENTS.md", pskills=("ws", ".agents/skills"), uskills=("home", ".agents/skills"), pmcp="settings.json", umcp="settings.json", mcp_key="context_servers", mcp_style="zed"),
    "opencode": dict(pdir=".opencode", udir=".config/opencode", pdoc="AGENTS.md", udoc="AGENTS.md", pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True, pmcp=("ws", "opencode.json"), umcp="opencode.json", mcp_key="mcp", mcp_style="opencode", legacy=[("mcp", "project", ".opencode/opencode.json")]),
    "kimi-code": dict(pdir=".kimi-code", udir=".kimi-code", configured_udir=True, pdoc="AGENTS.md", udoc="AGENTS.md", pskills=True, uskills=True, pmcp="mcp.json", umcp="mcp.json", legacy=[("instructions", "user", ".kimi/AGENTS.md"), ("skills", "user", ".kimi/skills"), ("mcp", "user", ".kimi/mcp.json")]),
    "qwen-code": dict(pdir=".qwen", udir=".qwen", pdoc="QWEN.md", udoc="QWEN.md", pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True, pmcp="settings.json", umcp="settings.json", mcp_style="qwen-code"),
    "pi": dict(pdir=".pi", udir=".pi/agent", pdoc="AGENTS.md", udoc="AGENTS.md", pskills=True, uskills=True, pcmds="prompts", ucmds="prompts", pmcp="mcp.json", umcp="mcp.json", mcp_style="pi", rule_manual_style="manual_skill"),
    "kiro": dict(pdir=".kiro", udir=".kiro", pdoc="AGENTS.md", prules="steering", urules="steering", pskills=True, uskills=True, pagents=True, uagents=True, phooks=True, pmcp="settings/mcp.json", umcp="settings/mcp.json", rule_glob_style="kiro_filematch", rule_model_style="kiro_auto", rule_manual_style="kiro_manual"),
    "junie": dict(pdir=".junie", udir=".junie", pdoc=".junie/AGENTS.md", prules=True, pskills=True, uskills=True, pagents=True, uagents=True, pmcp="mcp/mcp.json", umcp="mcp/mcp.json", legacy=[("instructions", "project", "AGENTS.md"), ("instructions", "project", ".junie/guidelines.md")]),
    "codebuddy": dict(pdir=".codebuddy", udir=".codebuddy", configured_udir=True, pdoc="CODEBUDDY.md", prules=True, udoc="CODEBUDDY.md", urules=True, pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True, phooks="settings.json", uhooks="settings.json", pmcp=".mcp.json", umcp=".mcp.json", legacy=[("instructions", "project", "AGENTS.md"), ("mcp", "project", ".mcp.json")], rule_glob_style="globs_md", rule_model_style="desc_md", hooks_in_settings=True),
    "codebuddy-ide": dict(pdir=".codebuddy", udir=".codebuddy", prules=True, urules=True, pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True, pmcp="mcp.json", umcp="mcp.json", rule_glob_style="globs_md", rule_model_style="desc_md"),
    "qoder": dict(pdir=".qoder", udir=".qoder", pdoc="AGENTS.md", prules=True, urules=True, pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True, phooks="settings.json", uhooks="settings.json", pmcp="settings.json", umcp="settings.json", rule_glob_style="globs_md", rule_model_style="desc_md", hooks_in_settings=True),
    "qoder-cn": dict(pdir=".lingma", udir=".lingma", prules=True, urules=True, pskills=True, uskills=True, pmcp="mcp.json", umcp="mcp.json", legacy=[("skills", "project", ".agents/skills"), ("skills", "project", ".qoder/skills"), ("skills", "user", ".qoder-cn/skills")], rule_glob_style="globs_md", rule_model_style="desc_md"),
    "roo-code": dict(pdir=".roo", udir=".roo", prules=True, urules=True, pskills=True, uskills=True, pmcp="mcp.json", legacy=[("instructions", "project", ".roorules")]),
    "augment-code": dict(pdir=".augment", udir=".augment", prules=True, urules=True, pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, pmcp="settings.json", umcp="settings.json", legacy=[("instructions", "project", ".augment-guidelines")], rule_glob_style="globs_md", user_rules_always_apply=True),
    "factory-droid": dict(pdir=".factory", udir=".factory", pdoc="AGENTS.md", pskills=True, uskills=True, pcmds=True, ucmds=True, pagents="droids", uagents="droids", phooks="hooks.json", uhooks="hooks.json", pmcp="mcp.json", umcp="mcp.json", legacy=[("skills", "project", ".agents/skills"), ("skills", "user", ".agents/skills")]),
    "continue": dict(pdir=".continue", prules=True, pcmds="prompts", rule_glob_style="globs_md", rule_model_style="desc_md"),
    "amp": dict(pdir=".agents", udir=".config/amp", pdoc="AGENTS.md", pskills=True, uskills=("home", ".config/agents/skills"), umcp="settings.json", umcp_key="/amp.mcpServers", legacy=[("skills", "project", ".claude/skills")]),
    "goose": dict(pdir=".goose", udir=".config/goose", pdoc=".goosehints", udoc=".goosehints", pskills=True, legacy=[("skills", "project", ".agents/skills")]),
    "devin": dict(pdir=".devin", udir=".config/devin", pdoc="AGENTS.md", udoc="AGENTS.md", prules=True, pskills=True, uskills=True, pmcp="mcp_config.json"),
    "warp": dict(pdir=".agents", udir=".agents", pdoc="AGENTS.md", pskills=True, uskills=True, pmcp=("ws", ".warp/.mcp.json"), umcp=("home", ".warp/.mcp.json"), legacy=[("instructions", "project", "WARP.md"), ("skills", "project", ".warp/skills")]),
    "openhands": dict(pdir=".agents", udir=".openhands", pdoc="AGENTS.md", pskills=True, uskills=True, legacy=[("skills", "project", ".openhands/skills")]),
    "aider": dict(pdoc="CONVENTIONS.md"),
    "comate": dict(pdir=".comate", udir=".comate", prules=True, urules=True, pskills=True, uskills=True, pagents=True, uagents=True, rule_glob_style="globs_md", rule_model_style="desc_md"),
    "minimax-code": dict(pdir=".minimax", udir=".minimax", pdoc="AGENTS.md", udoc="AGENTS.md", pskills=True, uskills=True, pmcp="mcp.json", umcp="mcp.json"),
    "mistral-vibe": dict(pdir=".vibe", udir=".vibe", pdoc="AGENTS.md", pskills=True, uskills=True, pagents=True, uagents=True, pmcp="config.toml", umcp="config.toml", mcp_key="mcp_servers", mcp_style="vibe_toml", legacy=[("skills", "project", ".agents/skills")]),
    "crush": dict(pdir=".crush", udir=".config/crush", pdoc="AGENTS.md", pskills=True, uskills=True, pmcp=("ws", "crush.json"), umcp="crush.json", mcp_key="mcp", mcp_style="opencode", legacy=[("instructions", "project", "CRUSH.md"), ("mcp", "project", ".crush.json")]),
    "forge": dict(pdir=".forge", udir=".forge", pdoc="AGENTS.md", pskills=True, uskills=True, pcmds=True, pagents=True),
    "codely": dict(pdir=".codely-cli", udir=".codely-cli", pdoc="CODELY.md", pskills=True, uskills=True, pcmds=True, pagents=True, pmcp="mcp.json", umcp="mcp.json"),
    "zcode": dict(pdir=".zcode", udir=".zcode", pdoc="AGENTS.md", prules=True, urules=True, pskills=True, uskills=True, pmcp="mcp.json", umcp="mcp.json"),
    "gitlab-duo": dict(pdir=".gitlab/duo", udir=".gitlab/duo", pskills=True, uskills=True, pmcp="mcp.json", legacy=[("skills", "project", ".agents/skills"), ("skills", "user", ".agents/skills")]),
    "rovodev": dict(pdir=".rovodev", udir=".rovodev", pdoc="AGENTS.md", pskills=True, uskills=True, pagents="subagents", uagents="subagents", umcp="mcp.json", legacy=[("skills", "project", ".agents/skills"), ("skills", "user", ".agents/skills"), ("mcp", "user", ".rovodev/mcp_config.json")]),
    "blackbox": dict(pdir=".blackbox", udir=".blackbox", pdoc="AGENTS.md", pskills=True, umcp="mcp.json"),
    "replit": dict(pdir=".agents", pdoc="replit.md", pskills=True),
    "zencoder": dict(pdir=".zencoder", udir=".zencoder", prules=True, pskills=("ws", ".agents/skills"), legacy=[("skills", "project", ".zencoder/skills")]),
    "openclaw": dict(pdoc="AGENTS.md", pskills=("ws", "skills"), uskills=("home", ".openclaw/skills")),
    "hermes": dict(pdir=".agents", udir=".hermes", pskills=True, uskills=True),
    "trae-work": dict(pdir=".trae", udir=".trae-cn", prules=True, urules="user_rules", pskills=True, legacy=[("instructions", "project", "AGENTS.md"), ("instructions", "project", "CLAUDE.md"), ("instructions", "project", "CLAUDE.local.md")]),
    "jetbrains-ai": dict(pdir=".aiassistant", prules="rules", pskills=("ws", ".agents/skills")),
    "ona": dict(pdir=".ona", pdoc="AGENTS.md", pskills=True, legacy=[("skills", "project", ".agents/skills"), ("skills", "project", ".claude/skills")]),
    "codebuff": dict(pdir=".agents", pskills=True, pagents=True, pmcp="mcp.json"),
    "amazon-q": dict(pdir=".amazonq", prules=True, pmcp="mcp.json", legacy=[("mcp", "project", ".amazonq/default.json")]),
    "firebase-studio": dict(pdir=".idx", pdoc="AGENTS.md", pmcp="mcp.json"),
    "ibm-bob": dict(pdir=".bob", udir=".bob", pdoc="AGENTS.md", prules=True, pskills=True, uskills=True, umcp="settings/mcp.json"),
    "letta-code": dict(pdir=".agents", udir=".letta", pdoc="AGENTS.md", pskills=True, uskills=True),
}


def _resolve_env_override_path(var: str, *, require_dir: bool = True) -> Path:
    expanded = Path(os.environ[var]).expanduser()
    label = "product directory" if require_dir else "file path"
    if not expanded.is_absolute() or ".." in expanded.parts:
        raise SafetyRefusalError("invalid_product_root", f"{var} must be an absolute {label}")
    if require_dir:
        physical = expanded.resolve(strict=False)
        if physical == Path(physical.anchor) or (physical.exists() and not physical.is_dir()):
            raise SafetyRefusalError("invalid_product_root", f"{var} must be an absolute product directory")
    return expanded


def _trae_user_mcp_path(home: Path, app_name: str) -> Path:
    if sys.platform == "darwin":
        return home / "Library/Application Support" / app_name / "User/mcp.json"
    if os.name == "nt":
        return home / "AppData/Roaming" / app_name / "User/mcp.json"
    return home / ".config" / app_name / "User/mcp.json"


def _trae_excluded_user_paths(dot_dir: str) -> tuple[tuple[str, str], ...]:
    return (
        (f"{dot_dir}/trae-jwt-token", "excluded_auth_token"),
        (f"{dot_dir}/builtin_skills", "excluded_builtin_assets"),
        (f"{dot_dir}/builtin", "excluded_builtin_assets"),
        (f"{dot_dir}/hub_event_cache", "excluded_state_or_history_dir"),
        (f"{dot_dir}/permission", "excluded_state_or_history_dir"),
        (f"{dot_dir}/memory", "excluded_state_or_history_dir"),
    )


def _subpath(base: Path, spec: str | Path | tuple[str, str] | bool | None, default: str = "", *, ws: Path, home: Path) -> Path | None:
    if spec is False or spec is None:
        return None
    if spec is True:
        return base / default
    if isinstance(spec, tuple):
        return (ws if spec[0] == "ws" else home) / spec[1]
    return spec if isinstance(spec, Path) else (base / spec)


def _make_profile_paths(
    profile: str, ws: Path, home: Path, *,
    pdir: str | None = None, udir: str | Path | None = None,
    configured: Path | None = None, configured_udir: bool = False,
    pdoc: str | Path | None = None, udoc: str | Path | None = None,
    prules: Any = False, urules: Any = False, pskills: Any = False, uskills: Any = False,
    pcmds: Any = False, ucmds: Any = False, pagents: Any = False, uagents: Any = False,
    pworkflows: Any = False, uworkflows: Any = False, phooks: Any = False, uhooks: Any = False,
    pmcp: Any = None, umcp: Any = None, mcp_key: str = "mcpServers", mcp_style: str = "mcpServers",
    pmcp_key: str | None = None, pmcp_style: str | None = None,
    umcp_key: str | None = None, umcp_style: str | None = None,
    legacy: Iterable[tuple[str, str, str | Path]] = (),
    **extra: Any,
) -> ProfilePaths:
    pbase = (ws / pdir) if pdir else ws
    eff_udir = configured if (configured_udir and configured is not None) else udir
    ubase = (eff_udir if isinstance(eff_udir, Path) else (home / eff_udir)) if eff_udir else home
    sp = partial(_subpath, ws=ws, home=home)
    norm_legacy = [(cat, sc, lp if isinstance(lp, Path) else ((ws if sc == "project" else home) / lp)) for cat, sc, lp in legacy]
    return ProfilePaths(
        profile,
        proj_doc=sp(ws, pdoc), proj_rules=sp(pbase, prules, "rules"),
        user_doc=sp(ubase, udoc), user_rules=sp(ubase, urules, "rules"),
        proj_skills=sp(pbase, pskills, "skills"), user_skills=sp(ubase, uskills, "skills"),
        proj_cmds=sp(pbase, pcmds, "commands"), user_cmds=sp(ubase, ucmds, "commands"),
        proj_agents=sp(pbase, pagents, "agents"), user_agents=sp(ubase, uagents, "agents"),
        proj_workflows=sp(pbase, pworkflows, "workflows"), user_workflows=sp(ubase, uworkflows, "workflows"),
        proj_hooks=sp(pbase, phooks, "hooks"), user_hooks=sp(ubase, uhooks, "hooks"),
        proj_mcp=sp(pbase, pmcp), proj_mcp_key=pmcp_key or mcp_key, proj_mcp_style=pmcp_style or mcp_style,
        user_mcp=sp(ubase, umcp), user_mcp_key=umcp_key or mcp_key, user_mcp_style=umcp_style or mcp_style,
        legacy=norm_legacy, user_product_root=configured, **extra,
    )


def get_profile_paths(profile: str, ws: Path, home: Path) -> ProfilePaths:
    p = resolve_profile(profile)
    use_env = home == Path.home().resolve()
    var = _PRODUCT_ROOT_ENV_VARS.get(p)
    configured = _resolve_env_override_path(var, require_dir=True) if (use_env and var and os.environ.get(var)) else None
    mp = partial(_make_profile_paths, p, ws, home, configured=configured)

    if spec := _STATIC_PROFILE_SPECS.get(p):
        return mp(**spec)
    if p == "claude-code":
        cchome = configured or (home / ".claude")
        return mp(
            pdir=".claude", udir=cchome, pdoc="CLAUDE.md", prules=True, udoc="CLAUDE.md", urules=True,
            pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True,
            phooks="settings.json", uhooks="settings.json",
            pmcp=("ws", ".mcp.json"), umcp=(cchome / ".claude.json") if configured else (home / ".claude.json"),
            mcp_style="claude-code", user_memory=cchome / "memory",
            legacy=[("instructions", "project", ".claude/CLAUDE.md"), ("instructions", "project", "CLAUDE.local.md")],
            rule_glob_style="paths", rule_manual_style="manual_skill", hooks_in_settings=True,
        )
    if p == "codex":
        chome = configured or (home / ".codex")
        return mp(
            pdir=".codex", udir=chome, pdoc="AGENTS.md", udoc="AGENTS.md",
            pskills=("ws", ".agents/skills"), uskills=("home", ".agents/skills"), ucmds="prompts",
            pagents=True, uagents=True, phooks="hooks.json", uhooks="hooks.json",
            pmcp="config.toml", umcp="config.toml", mcp_key="mcp_servers", mcp_style="codex_toml",
            legacy=[("skills", "project", ".codex/skills"), ("skills", "user", chome / "skills")],
            skip_hidden_skills=True,
        )
    if p == "antigravity":
        return mp(
            pdir=".agents", udir=".gemini/config", pdoc="AGENTS.md", prules=True, udoc="AGENTS.md", urules=True,
            pskills=True, uskills=configured or (home / ".gemini/config/skills"),
            pagents=True, uagents=True, pworkflows=True, uworkflows=True, phooks="hooks.json", uhooks="hooks.json",
            pmcp="mcp_config.json", umcp="mcp_config.json", mcp_style="antigravity",
            legacy=[
                ("instructions", "project", "GEMINI.md"), ("instructions", "project", ".agents/AGENTS.md"),
                ("instructions", "project", ".agents/GEMINI.md"), ("instructions", "project", ".agent/rules"),
                ("instructions", "user", ".gemini/config/GEMINI.md"), ("instructions", "user", ".gemini/AGENTS.md"),
                ("instructions", "user", ".gemini/GEMINI.md"), ("skills", "project", ".agent/skills"),
                ("skills", "project", "_agents/skills"), ("skills", "project", "_agent/skills"),
                ("skills", "user", ".gemini/antigravity/skills"), ("skills", "user", ".gemini/antigravity-cli/skills"),
                ("skills", "user", ".gemini/skills"), ("workflows", "project", ".agent/workflows"),
                ("mcp", "user", ".gemini/antigravity/mcp_config.json"),
            ],
            rule_glob_style="trigger_glob", rule_model_style="trigger_model", rule_manual_style="trigger_manual",
        )
    if p == "cline":
        cline_umcp = (
            _resolve_env_override_path("CLINE_MCP_SETTINGS_PATH", require_dir=False)
            if (use_env and os.environ.get("CLINE_MCP_SETTINGS_PATH"))
            else (home / ".cline/data/settings/cline_mcp_settings.json")
        )
        has_legacy = (ws / ".clinerules").exists() or (ws / ".clinerules").is_symlink()
        pr, alt = ((ws / ".clinerules"), (ws / ".cline/rules")) if has_legacy else ((ws / ".cline/rules"), (ws / ".clinerules"))
        return mp(
            pdir=".cline", udir=".cline", prules=pr, urules=True, pskills=True, uskills=True,
            pworkflows=True, uworkflows=True, phooks=True, uhooks=True, umcp=cline_umcp, umcp_style="cline",
            legacy=[("instructions", "project", alt), ("workflows", "project", ".clinerules/workflows"), ("hooks", "project", ".clinerules/hooks"), ("skills", "project", ".agents/skills")],
        )
    if p in ("trae-cn", "trae"):
        user_dot = ".trae-cn" if p == "trae-cn" else ".trae"
        app_name = "Trae CN" if p == "trae-cn" else "Trae"
        extra_legacy = (
            [("instructions", "user", ".trae/user_rules.md"), ("instructions", "user", ".trae/user_rules"), ("hooks", "user", ".trae/hooks.json")]
            if p == "trae-cn" else [("instructions", "user", ".trae/user_rules")]
        )
        return mp(
            pdir=".trae", udir=user_dot, prules=True, udoc="user_rules.md", urules=True,
            pskills=True, uskills=True, pcmds=True, ucmds=True, pagents=True, uagents=True,
            phooks="hooks.json", uhooks="hooks.json", pmcp="mcp.json", umcp=_trae_user_mcp_path(home, app_name),
            legacy=[("skills", "project", ".agents/skills"), *extra_legacy],
            rule_glob_style="globs_md", rule_model_style="desc_md", excluded_user_paths=_trae_excluded_user_paths(user_dot),
        )
    raise KeyError(p)


def configured_product_roots(profiles: Iterable[str], ws: Path, home: Path) -> tuple[Path, ...]:
    return tuple(
        root for profile in dict.fromkeys(profiles)
        if (root := get_profile_paths(profile, ws, home).user_product_root) is not None
    )


@dataclass
class DiscoveredRule:
    slug: str
    scope: str
    kind: str
    body: str
    globs: list[str] = field(default_factory=list)
    description: str = ""
    source_path: Path = field(default_factory=Path)
    source_profile: str = ""
    directory_scoped: bool = False
    is_override: bool = False


def _strip_inline_code_spans(line: str) -> str:
    """Linear-time CommonMark inline backtick code-span stripper (handles multi-backtick spans)."""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        if line[i] != "`":
            out.append(line[i])
            i += 1
            continue
        j = i
        while j < n and line[j] == "`":
            j += 1
        tick_len = j - i
        # Search for matching exact-length closing backtick run
        k = j
        found = -1
        while k < n:
            if line[k] != "`":
                k += 1
                continue
            m = k
            while m < n and line[m] == "`":
                m += 1
            if m - k == tick_len:
                found = m
                break
            k = m
        if found != -1:
            out.append(" ")
            i = found
        else:
            out.append(line[i:j])
            i = j
    return "".join(out)


def _strip_markdown_code(text: str) -> str:
    """Linear-time CommonMark fenced code-block + inline code-span stripper (CRLF-safe)."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    out_lines: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in normalized.split("\n"):
        # Count up to 3 leading spaces per CommonMark fence indentation rules
        idx = 0
        while idx < len(line) and idx < 3 and line[idx] == " ":
            idx += 1
        rest = line[idx:]
        if fence_char:
            if rest.startswith(fence_char):
                run = 0
                while run < len(rest) and rest[run] == fence_char:
                    run += 1
                if run >= fence_len and rest[run:].strip(" \t") == "":
                    fence_char = ""
                    fence_len = 0
            out_lines.append("")
            continue
        if rest and rest[0] in ("`", "~"):
            ch = rest[0]
            run = 0
            while run < len(rest) and rest[run] == ch:
                run += 1
            info = rest[run:]
            if run >= 3 and (ch == "~" or "`" not in info):
                fence_char = ch
                fence_len = run
                out_lines.append("")
                continue
        out_lines.append(_strip_inline_code_spans(line))
    return "\n".join(out_lines)


def rule_deferral(rule: DiscoveredRule) -> str | None:
    if rule.directory_scoped:
        return "directory_scope_requires_manual_mapping"
    if rule.source_profile == "claude-code" and re.search(r"(?<![\w\\])@\S", _strip_markdown_code(rule.body)):
        return "claude_import_dependencies_require_manual_mapping"
    return None


@dataclass
class DiscoveredSkill:
    name: str
    scope: str
    directory: Path
    meta: dict[str, Any]
    body: str
    digest: str
    source_profile: str
    auth_root: Path | None = None
    verified_files: dict[Path, tuple[bytes, bool]] | None = None


@dataclass
class DiscoveredDocItem:
    category: str
    name: str
    scope: str
    path: Path
    content: bytes
    source_profile: str
    executable: bool = False
    subkind: str = ""
    secrets: list[dict[str, str]] = field(default_factory=list)


@dataclass
class DiscoveredEnvFile:
    name: str
    scope: str
    path: Path
    raw_text: str
    secrets: list[dict[str, str]]


@dataclass
class ProfileInventory:
    profile: str
    rules: list[DiscoveredRule] = field(default_factory=list)
    skills: list[DiscoveredSkill] = field(default_factory=list)
    mcp_servers: dict[str, list[NormalizedMcp]] = field(default_factory=lambda: {"project": [], "user": []})
    doc_items: list[DiscoveredDocItem] = field(default_factory=list)
    env_files: list[DiscoveredEnvFile] = field(default_factory=list)
    excluded: list[dict[str, str]] = field(default_factory=list)

    def has_any(self) -> bool:
        return bool(self.rules or self.skills or self.mcp_servers["project"] or self.mcp_servers["user"] or self.doc_items or self.env_files)


def logical_path_str(path: Path, workspace: Path, home: Path) -> str:
    r, w, h = path.resolve(strict=False), workspace.resolve(strict=False), home.resolve(strict=False)
    for root, label in ((w, "$WORKSPACE"), (h, "$HOME")):
        if r.is_relative_to(root):
            rel = r.relative_to(root).as_posix()
            return f"{label}/{rel}" if rel != "." else label
    return path.name


def _append_excluded(out: list[dict[str, str]], path: Path, workspace: Path, home: Path, reason: str) -> None:
    lp = logical_path_str(path, workspace, home)
    if not any(x.get("path") == lp and x.get("reason") == reason for x in out):
        out.append({"path": lp, "reason": reason})


def _record_existing_exclusions(pairs: Iterable[tuple[Path, str]], workspace: Path, home: Path, out: list[dict[str, str]]) -> None:
    for ex_p, ex_r in pairs:
        if ex_p.exists():
            _append_excluded(out, ex_p, workspace, home, ex_r)


def scan_excluded_nearby(base: Path, workspace: Path, home: Path, out: list[dict[str, str]]) -> None:
    if not base.exists() or base.is_symlink() or not base.is_dir():
        return
    seen = {x["path"] for x in out}
    for entry in sorted(base.iterdir()):
        lp = logical_path_str(entry, workspace, home)
        if lp in seen:
            continue
        if entry.is_dir() and entry.name in EXCLUDED_DIR_NAMES:
            out.append({"path": lp, "reason": "excluded_state_or_history_dir"})
            seen.add(lp)
        elif entry.is_file() and (entry.name in EXCLUDED_FILE_NAMES or entry.name.endswith(EXCLUDED_SUFFIXES)):
            out.append({"path": lp, "reason": "excluded_history_or_db_file"})
            seen.add(lp)


_ROOT_INSTRUCTION_NAMES = frozenset({
    "AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md", "GEMINI.md",
    "QWEN.md", "CODEBUDDY.md", "guidelines.md", "copilot-instructions.md",
    ".cursorrules", ".windsurfrules", ".augment-guidelines", "global_rules.md",
    "user_rules.md", "user_rules", ".goosehints", "WARP.md", "CONVENTIONS.md",
    "CRUSH.md", "CODELY.md",
})
