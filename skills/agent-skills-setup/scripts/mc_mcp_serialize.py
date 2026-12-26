from __future__ import annotations

import re
import sys
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import mc_parsers as _PARSERS  # noqa: E402

if TYPE_CHECKING:
    from mc_parsers import NormalizedMcp


class UnrepresentableMcpServer(Exception):
    """Defer if the target cannot preserve source restrictions."""


def vscode_env(value: str) -> str:
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", r"${env:\1}", value)


def _serialize_zed_mcp_entry(
    srv: NormalizedMcp,
    url: str | None,
    args: list[str],
    env_out: dict[str, str],
    hdr_out: dict[str, str],
) -> dict[str, Any]:
    if srv.url:
        entry: dict[str, Any] = {"url": url, **({"headers": hdr_out} if hdr_out else {})}
    else:
        if srv.cwd:
            raise UnrepresentableMcpServer("Zed cannot preserve an explicit MCP working directory")
        entry = {"command": {"path": srv.command or "", "args": args, **({"env": env_out} if env_out else {})}}
    if srv.disabled:
        entry["disabled"] = True
    return entry


def _serialize_opencode_mcp_entry(
    srv: NormalizedMcp,
    url: str | None,
    args: list[str],
    env_out: dict[str, str],
    hdr_out: dict[str, str],
) -> dict[str, Any]:
    if srv.url:
        return {"type": "remote", "url": url, "enabled": not srv.disabled, **({"headers": hdr_out} if hdr_out else {})}
    entry: dict[str, Any] = {"type": "local", "command": ([srv.command] if srv.command else []) + args, "enabled": not srv.disabled}
    if env_out:
        entry["environment"] = env_out
    if srv.cwd:
        cwd = srv.cwd
        if "${" in cwd or "{env:" in cwd or cwd.startswith("~") or (
            srv.source_profile != "opencode" and not (Path(cwd).is_absolute() or PureWindowsPath(cwd).is_absolute())
        ):
            raise UnrepresentableMcpServer("OpenCode needs a verified MCP working-directory base")
        entry["cwd"] = cwd
    return entry


def serialize_mcp_for_json_style(
    srv: NormalizedMcp,
    target_style: str,
    redact_secrets: bool,
) -> tuple[dict[str, Any], list[str]]:
    notes = [f"Excluded non-portable grants: {', '.join(sorted(srv.stripped_grants))}"] if srv.stripped_grants else []
    if srv.knob_only and target_style == "pi":
        return {"enabled": not srv.disabled}, notes
    if srv.knob_only:
        notes.append("Pi knob-only override lacks command/url; preserved enabled flag only")

    vs = target_style == "vscode"
    url, args = srv.resolved_url_and_args(redact_secrets)
    if vs:
        args = [vscode_env(arg) for arg in args]
        url = vscode_env(url) if url else url

    env_out: dict[str, str] = {}
    for k, v in srv.env.items():
        if ref := _PARSERS._normalize_placeholder_ref(v, vscode=vs):
            env_out[k] = ref
        elif _PARSERS.INPUT_PLACEHOLDER_RE.match(v):
            if not vs:
                notes.append(f"VS Code ${{input:...}} in '{k}' requires rebinding on {target_style}")
            env_out[k] = v
        elif redact_secrets and _PARSERS.is_secret_kv(k, v):
            env_out[k] = _PARSERS._format_env_ref(k, vscode=vs)
        else:
            env_out[k] = v

    hdr_out: dict[str, str] = {}
    for k, v in srv.headers.items():
        if ref := _PARSERS._normalize_placeholder_ref(v, vscode=vs, allow_bearer=True):
            hdr_out[k] = ref
        elif redact_secrets and "${input:" not in v:
            binding = srv.header_binding(k, v)
            hdr_out[k] = vscode_env(binding) if vs else binding
        else:
            hdr_out[k] = v

    if target_style in {"zed", "opencode"} and (srv.tool_allow or srv.tool_deny):
        raise UnrepresentableMcpServer(f"{target_style}: cannot preserve MCP tool allow/deny lists")
    if target_style == "antigravity" and srv.url and srv.transport == "sse":
        raise UnrepresentableMcpServer("antigravity does not support legacy HTTP+SSE transport; use Streamable HTTP or bridge via 'npx -y mcp-remote <url>'")
    if target_style == "zed":
        return _serialize_zed_mcp_entry(srv, url, args, env_out, hdr_out), notes
    if target_style == "opencode":
        return _serialize_opencode_mcp_entry(srv, url, args, env_out, hdr_out), notes

    entry: dict[str, Any] = {}
    if srv.url:
        if vs or target_style == "claude-code":
            entry["type"] = "sse" if srv.transport == "sse" else "http"
            entry["url"] = url
        elif target_style == "gemini-cli":
            entry["url" if srv.transport == "sse" else "httpUrl"] = url
        elif target_style == "windsurf":
            entry["serverUrl"] = url
        else:
            entry["url"] = url
        if hdr_out:
            entry["headers"] = hdr_out
    else:
        if vs:
            entry["type"] = "stdio"
        if srv.command:
            entry["command"] = srv.command
        if args:
            entry["args"] = args
        if srv.cwd:
            entry["cwd"] = srv.cwd
        if env_out:
            entry["env"] = env_out

    if srv.disabled:
        entry["enabled" if target_style == "pi" else "disabled"] = False if target_style == "pi" else True
    if target_style == "antigravity":
        t_sec = srv.timeout if srv.timeout is not None else (srv.tool_timeout_sec if srv.tool_timeout_sec is not None else srv.startup_timeout_sec)
        if t_sec is not None:
            entry["timeoutSeconds"] = int(t_sec) if isinstance(t_sec, (int, float)) else t_sec
    elif srv.timeout is not None:
        entry["timeout"] = srv.timeout
    if target_style == "mcpServers":
        for key in ("startup_timeout_sec", "tool_timeout_sec"):
            if (value := getattr(srv, key)) is not None:
                entry[key] = value
    if srv.tool_allow:
        entry["includeTools" if target_style == "gemini-cli" else ("enabledTools" if target_style == "antigravity" else "allowedTools")] = list(srv.tool_allow)
    if srv.tool_deny:
        entry["excludeTools" if target_style == "gemini-cli" else "disabledTools"] = list(srv.tool_deny)
    return entry, notes


def toml_str(val: str) -> str:
    esc = val.replace("\\", "\\\\").replace('"', '\\"').replace("\b", "\\b").replace("\t", "\\t").replace("\n", "\\n").replace("\f", "\\f").replace("\r", "\\r")
    return f'"{esc}"'


def toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else toml_str(key)


def render_codex_toml_server_block(
    srv: NormalizedMcp,
    redact_secrets: bool,
    key_path: str = "mcp_servers",
) -> tuple[str | None, list[str], bool]:
    notes = [f"Excluded non-portable grants: {', '.join(sorted(srv.stripped_grants))}"] if srv.stripped_grants else []
    if srv.knob_only:
        notes.append(f"Deferred knob-only MCP entry '{srv.name}': Codex requires command or url")
        return None, notes, False

    tname = ".".join(toml_key(k) for k in [*_PARSERS.split_key_path(key_path), srv.name])
    lines = [f"[{tname}]"]
    url, args = srv.resolved_url_and_args(redact_secrets)
    has_lit = not redact_secrets and bool(
        (srv.url and _PARSERS.inspect_url_secrets(srv.url)[1])
        or (srv.args and _PARSERS.inspect_args_secrets(srv.args)[1])
    )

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
        if m := _PARSERS.ENV_PLACEHOLDER_RE.match(v):
            if m.group(1) != k:
                notes.append(f"env_rename_requires_rebinding: '{srv.name}' maps '{k}' from '${{{m.group(1)}}}'; Codex env_vars only forwards same-named variables")
                return None, notes, False
            env_vars.append(k)
        elif _PARSERS.INPUT_PLACEHOLDER_RE.match(v):
            notes.append(f"input_placeholder_requires_rebinding: '{k}' added to env_vars")
            env_vars.append(k)
        elif _PARSERS.is_secret_kv(k, v) and redact_secrets:
            env_vars.append(k)
            notes.append(f"Redacted secret '{k}' -> env_vars")
        else:
            lit_env[k] = v
            has_lit = has_lit or _PARSERS.is_secret_kv(k, v)
    if env_vars:
        lines.append(f"env_vars = [{', '.join(toml_str(x) for x in dict.fromkeys(env_vars))}]")

    bearer_env: str | None = None
    env_hdrs: dict[str, str] = {}
    lit_hdrs: dict[str, str] = {}
    for hk, hv in srv.headers.items():
        bm, em = _PARSERS.BEARER_ENV_RE.match(hv), _PARSERS.ENV_PLACEHOLDER_RE.match(hv)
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
