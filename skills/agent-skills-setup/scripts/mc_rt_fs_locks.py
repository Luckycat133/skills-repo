from __future__ import annotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    ARG_SECRET_FLAG_RE = ARG_SECRET_RE = BEARER_ENV_RE = BEARER_LITERAL_RE = BENIGN_ENV_KEYS = D = None
    ENV_PLACEHOLDER_RE = HEADER_LITERAL_RE = HEADER_SECRET_KEYS = INLINE_SECRET_RE = INPUT_PLACEHOLDER_RE = PY_ENV_LOOKUP_RE = None
    PureWindowsPath = SECRET_VALUE_RE = SENSITIVE_KEY_RE = URL_QUERY_SECRET_RE = URL_USERINFO_RE = _env_var_token = None
    _is_env_or_input_placeholder = _looks_like_placeholder = secret_fingerprint = split_key_path = None

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

def _format_env_ref(var_name: str, *, vscode: bool = False, opencode: bool = False) -> str:
    if opencode:
        return f"{{env:{var_name}}}"
    return f"${{env:{var_name}}}" if vscode else f"${{{var_name}}}"


def _normalize_placeholder_ref(value: str, *, vscode: bool = False, opencode: bool = False, allow_bearer: bool = False) -> str | None:
    if allow_bearer and (bm := BEARER_ENV_RE.match(value)):
        return f"Bearer {_format_env_ref(bm.group(1), vscode=vscode, opencode=opencode)}"
    if em := ENV_PLACEHOLDER_RE.match(value):
        return _format_env_ref(em.group(1), vscode=vscode, opencode=opencode)
    return None


def _str_dict(mapping: Any) -> dict[str, str]:
    return {str(k): str(v) for k, v in (mapping or {}).items()}


def is_secret_kv(key: str, value: str) -> bool:
    if not value or _looks_like_placeholder(value):
        return False
    if SENSITIVE_KEY_RE.search(key) or SECRET_VALUE_RE.search(value):
        return True
    if key.upper() in BENIGN_ENV_KEYS or value.lower() in ("true", "false") or re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        return False
    return True


def inspect_url_secrets(url: str) -> tuple[str, list[dict[str, str]]]:
    found: list[dict[str, str]] = []
    redacted = url
    if (m := URL_USERINFO_RE.match(redacted)) and not ENV_PLACEHOLDER_RE.match(m.group(3)):
        found.append({"name": "url_password", "sha256_prefix": secret_fingerprint(m.group(3))})
        redacted = f"{m.group(1)}{m.group(2)}:${{URL_PASSWORD}}@{m.group(4)}"

    def _q_repl(match: re.Match[str]) -> str:
        prefix, val = match.group(1), match.group(2)
        if _is_env_or_input_placeholder(val):
            return match.group(0)
        pname = prefix[1:-1]
        found.append({"name": f"url_query:{pname}", "sha256_prefix": secret_fingerprint(val)})
        return f"{prefix}${{{pname.upper()}}}"

    return URL_QUERY_SECRET_RE.sub(_q_repl, redacted), found


def _is_placeholder_arg_value(val: str) -> bool:
    hl = HEADER_LITERAL_RE.match(val)
    return _looks_like_placeholder(hl.group(2) if hl else val)


def inspect_args_secrets(args: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    found: list[dict[str, str]] = []
    redacted_args: list[str] = []
    pending_flag: str | None = None
    for idx, arg in enumerate(args):
        if pending_flag is not None:
            fk = _env_var_token(pending_flag)
            if not _is_placeholder_arg_value(arg):
                found.append({"name": f"arg:{fk}", "sha256_prefix": secret_fingerprint(arg)})
                redacted_args.append(f"${{{fk}}}")
            else:
                redacted_args.append(arg)
            pending_flag = None
            continue
        if ARG_SECRET_FLAG_RE.fullmatch(arg):
            pending_flag = arg.lstrip("-")
            redacted_args.append(arg)
            continue
        if (hl := HEADER_LITERAL_RE.match(arg)) and hl.group(1).lower() in HEADER_SECRET_KEYS and not _looks_like_placeholder(hl.group(2)):
            fk = _env_var_token(hl.group(1))
            found.append({"name": f"arg:{fk}", "sha256_prefix": secret_fingerprint(hl.group(2))})
            redacted_args.append(f"{hl.group(1)}:{D}{{{fk}}}")
            continue
        if (m := ARG_SECRET_RE.match(arg)) and not _is_placeholder_arg_value(m.group(2)):
            fk = _env_var_token(m.group(1).rstrip("=").lstrip("-"))
            found.append({"name": f"arg:{fk}", "sha256_prefix": secret_fingerprint(m.group(2))})
            redacted_args.append(f"{m.group(1)}${{{fk}}}")
            continue
        is_url = re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", arg) is not None
        if (SECRET_VALUE_RE.search(arg) or is_url) and not ENV_PLACEHOLDER_RE.match(arg):
            r_url, u_sec = inspect_url_secrets(arg)
            if u_sec:
                found.extend(u_sec)
                redacted_args.append(r_url)
            elif is_url:
                redacted_args.append(arg)
            else:
                found.append({"name": f"arg[{idx}]", "sha256_prefix": secret_fingerprint(arg)})
                redacted_args.append(f"${{SECRET_ARG_{idx}}}")
            continue
        redacted_args.append(arg)
    return redacted_args, found


def is_project_dotenv(name: str) -> bool:
    return "/" not in name and (name == ".env" or (name.startswith(".env.") and name != ".env.example"))


def _find_unescaped_quote(s: str, quote: str, start: int = 0) -> int | None:
    esc = False
    for idx in range(start, len(s)):
        ch = s[idx]
        if esc:
            esc = False
        elif quote == '"' and ch == "\\":
            esc = True
        elif ch == quote:
            return idx
    return None


def parse_dotenv_secrets(text: str, redact: bool = False) -> tuple[str, list[dict[str, str]]]:
    secrets: list[dict[str, str]] = []
    out_lines: list[str] = []
    lines = text.splitlines(keepends=True)
    i, n = 0, len(lines)
    while i < n:
        raw = lines[i]
        s = raw.strip()
        if not s or s.startswith("#") or "=" not in s:
            out_lines.append(raw)
            i += 1
            continue
        lhs, rhs = raw.split("=", 1)
        key = re.sub(r"^export[ \t]+", "", lhs.strip())
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            out_lines.append(raw)
            i += 1
            continue
        val = rhs.lstrip(" \t")
        span = [raw]
        if val and val[0] in ('"', "'"):
            q = val[0]
            close_idx = _find_unescaped_quote(val, q, 1)
            if close_idx is not None:
                unq = val[1:close_idx]
            else:
                parts = [val[1:]]
                while i + 1 < n:
                    i += 1
                    cont = lines[i]
                    span.append(cont)
                    c_end = _find_unescaped_quote(cont, q, 0)
                    if c_end is not None:
                        parts.append(cont[:c_end])
                        break
                    parts.append(cont)
                unq = "".join(parts)
        else:
            unq = re.split(r"\s+#", val.strip(), maxsplit=1)[0].strip()

        has_inline_tok = bool(SECRET_VALUE_RE.search(unq) or INLINE_SECRET_RE.search(unq) or BEARER_LITERAL_RE.search(unq))
        is_dotenv_secret = bool(SENSITIVE_KEY_RE.search(key) or has_inline_tok or key.upper().endswith(("_KEY", "_SECRET", "_TOKEN", "_PASSWORD", "_PWD")))
        if unq and not (_looks_like_placeholder(unq) or PY_ENV_LOOKUP_RE.fullmatch(unq)) and is_dotenv_secret:
            secrets.append({"name": key, "sha256_prefix": secret_fingerprint(unq)})
            if redact:
                out_lines.append(f"{lhs.rstrip()}=" + ("\n" if span[-1].endswith("\n") else ""))
                i += 1
                continue
        out_lines.extend(span)
        i += 1
    return "".join(out_lines), secrets


# --- Normalized MCP & Surgical Readers/Writers ---


@dataclass
class NormalizedMcp:
    name: str
    transport: str
    command: str | None = None
    args: list[str] = field(default_factory=list)
    url: str | None = None
    cwd: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    disabled: bool = False
    timeout: int | float | None = None
    startup_timeout_sec: int | float | None = None
    tool_timeout_sec: int | float | None = None
    bundle_import: bool = False
    tool_allow: list[str] = field(default_factory=list)
    tool_deny: list[str] = field(default_factory=list)
    knob_only: bool = False
    stripped_grants: list[str] = field(default_factory=list)
    source_profile: str = ""

    def header_binding(self, key: str, value: str) -> str:
        token = _env_var_token(f"{self.name}-{key}")
        return ("Bearer " if value.lower().startswith("bearer ") else "") + f"${{{token}}}"

    def deferred_reason(self) -> str | None:
        fields = [self.command or "", self.url or "", self.cwd or "", *self.args, *self.env.values(), *self.headers.values()]
        if any("${input:" in value for value in fields):
            return "VS Code input declarations need manual rebinding"
        if self.bundle_import and self.cwd and (Path(self.cwd).is_absolute() or PureWindowsPath(self.cwd).anchor):
            return "Absolute workspace path needs destination rebinding"
        return None

    def secret_summary(self) -> tuple[bool, list[dict[str, str]]]:
        items: list[dict[str, str]] = []
        if self.url:
            items.extend(inspect_url_secrets(self.url)[1])
        if self.args:
            items.extend(inspect_args_secrets(self.args)[1])
        items.extend({"name": k, "sha256_prefix": secret_fingerprint(v)} for k, v in sorted(self.env.items()) if is_secret_kv(k, v))
        items.extend({"name": f"header:{k}", "sha256_prefix": secret_fingerprint(v)} for k, v in sorted(self.headers.items()) if v and not _looks_like_placeholder(v))
        return bool(items), items

    def resolved_url_and_args(self, redact_secrets: bool) -> tuple[str | None, list[str]]:
        url_val = inspect_url_secrets(self.url)[0] if (redact_secrets and self.url) else self.url
        args_val = inspect_args_secrets(self.args)[0] if redact_secrets else list(self.args)
        return url_val, args_val

    def comparison_signature(self, redact_secrets: bool = False) -> dict[str, Any]:
        url_val, args_val = self.resolved_url_and_args(redact_secrets)
        norm_env = {
            k: (_normalize_placeholder_ref(v) or (f"${{{k}}}" if (redact_secrets and is_secret_kv(k, v)) else f"val:{secret_fingerprint(v)}"))
            for k, v in sorted(self.env.items())
        }
        norm_hdr = {
            k: (_normalize_placeholder_ref(v, allow_bearer=True) or (self.header_binding(k, v) if redact_secrets else f"val:{secret_fingerprint(v)}"))
            for k, v in sorted(self.headers.items())
        }
        norm_url: str | None = None
        if url_val:
            r_url, u_sec = inspect_url_secrets(url_val)
            norm_url = f"{r_url}#{secret_fingerprint(url_val)}" if u_sec else re.sub(r"\$?\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}", r"${\1}", url_val)
        return {
            "transport": self.transport, "command": self.command, "cwd": self.cwd,
            "args": [re.sub(r"\$?\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}", r"${\1}", f"sec:{secret_fingerprint(a)}" if SECRET_VALUE_RE.search(a) else a) for a in args_val],
            "url": norm_url, "env": norm_env, "headers": norm_hdr, "disabled": self.disabled, "knob_only": self.knob_only,
            "tool_allow": sorted(self.tool_allow), "tool_deny": sorted(self.tool_deny),
            "startup_timeout_sec": self.startup_timeout_sec,
            "tool_timeout_sec": self.tool_timeout_sec if self.tool_timeout_sec is not None else self.timeout,
        }




class UnrepresentableMcpServer(Exception):
    """Defer if the target cannot preserve source restrictions."""


def vscode_env(value: str) -> str:
    return re.sub(r"(?:\$\{(?:env:)?|\{env:)([A-Za-z_][A-Za-z0-9_]*)\}", r"${env:\1}", value)


def standard_env(value: str) -> str:
    return re.sub(r"(?:\$\{env:|\{env:)([A-Za-z_][A-Za-z0-9_]*)\}", r"${\1}", value)


def opencode_env(value: str) -> str:
    return re.sub(r"\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}", r"{env:\1}", value)


def _serialize_zed_mcp_entry(srv: NormalizedMcp, url: str | None, args: list[str], env_out: dict[str, str], hdr_out: dict[str, str]) -> dict[str, Any]:
    if srv.url:
        entry: dict[str, Any] = {"url": url, **({"headers": hdr_out} if hdr_out else {})}
    else:
        if srv.cwd:
            raise UnrepresentableMcpServer("Zed cannot preserve an explicit MCP working directory")
        entry = {"command": {"path": srv.command or "", "args": args, **({"env": env_out} if env_out else {})}}
    if srv.disabled:
        entry["disabled"] = True
    return entry


def _serialize_opencode_mcp_entry(srv: NormalizedMcp, url: str | None, args: list[str], env_out: dict[str, str], hdr_out: dict[str, str]) -> dict[str, Any]:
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


def serialize_mcp_for_json_style(srv: NormalizedMcp, target_style: str, redact_secrets: bool) -> tuple[dict[str, Any], list[str]]:
    notes = [f"Excluded non-portable grants: {', '.join(sorted(srv.stripped_grants))}"] if srv.stripped_grants else []
    if srv.knob_only and target_style == "pi":
        return {"enabled": not srv.disabled}, notes
    if srv.knob_only:
        notes.append("Pi knob-only override lacks command/url; preserved enabled flag only")

    vs = target_style == "vscode"
    oc = target_style == "opencode"
    url, args = srv.resolved_url_and_args(redact_secrets)
    if vs:
        args = [vscode_env(arg) for arg in args]
        url = vscode_env(url) if url else url
    elif oc:
        args = [opencode_env(arg) for arg in args]
        url = opencode_env(url) if url else url
    else:
        args = [standard_env(arg) for arg in args]
        url = standard_env(url) if url else url

    env_out: dict[str, str] = {}
    for k, v in srv.env.items():
        if ref := _normalize_placeholder_ref(v, vscode=vs, opencode=oc):
            env_out[k] = ref
        elif INPUT_PLACEHOLDER_RE.match(v):
            if not vs:
                notes.append(f"VS Code ${{input:...}} in '{k}' requires rebinding on {target_style}")
            env_out[k] = v
        elif redact_secrets and is_secret_kv(k, v):
            env_out[k] = _format_env_ref(k, vscode=vs, opencode=oc)
        else:
            env_out[k] = v

    hdr_out: dict[str, str] = {}
    for k, v in srv.headers.items():
        if ref := _normalize_placeholder_ref(v, vscode=vs, opencode=oc, allow_bearer=True):
            hdr_out[k] = ref
        elif redact_secrets and "${input:" not in v:
            binding = srv.header_binding(k, v)
            hdr_out[k] = vscode_env(binding) if vs else (opencode_env(binding) if oc else binding)
        else:
            hdr_out[k] = v

    if target_style in {"zed", "opencode"} and (srv.tool_allow or srv.tool_deny):
        raise UnrepresentableMcpServer(f"{target_style}: cannot preserve MCP tool allow/deny lists")
    if target_style == "antigravity" and srv.url and srv.transport == "sse":
        raise UnrepresentableMcpServer("antigravity does not support legacy HTTP+SSE transport; use Streamable HTTP or bridge via a user-approved, version-pinned local SSE-to-stdio bridge (e.g. mcp-remote@<pinned-version>)")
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


def render_vibe_toml_server_block(srv: NormalizedMcp, redact_secrets: bool, key_path: str = "mcp_servers") -> tuple[str | None, list[str], bool]:
    """Render a Mistral Vibe 3.x [[mcp_servers]] array-of-tables TOML entry."""
    notes = [f"Excluded non-portable grants: {', '.join(sorted(srv.stripped_grants))}"] if srv.stripped_grants else []
    if srv.knob_only:
        notes.append(f"Deferred knob-only MCP entry '{srv.name}': Mistral Vibe requires command or url")
        return None, notes, False
    if srv.url and srv.transport == "sse":
        notes.append(f"Deferred SSE MCP entry '{srv.name}': Mistral Vibe schema supports stdio, http, and streamable-http")
        return None, notes, False
    if srv.tool_allow:
        notes.append(f"Deferred MCP entry '{srv.name}': Mistral Vibe schema cannot preserve tool allowlists (only disabled_tools)")
        return None, notes, False

    arr_name = ".".join(toml_key(k) for k in split_key_path(key_path or "mcp_servers"))
    url, args = srv.resolved_url_and_args(redact_secrets)
    has_lit = not redact_secrets and bool((srv.url and inspect_url_secrets(srv.url)[1]) or (srv.args and inspect_args_secrets(srv.args)[1]))
    transport = ("http" if srv.transport == "http" else "streamable-http") if url else "stdio"

    lines = [
        f"[[{arr_name}]]",
        f"name = {toml_str(srv.name)}",
        f"transport = {toml_str(transport)}",
    ]
    if url:
        lines.append(f"url = {toml_str(url)}")
    else:
        if not srv.command:
            notes.append(f"Deferred stdio MCP entry '{srv.name}': missing command")
            return None, notes, False
        lines.append(f"command = {toml_str(srv.command)}")
        if args:
            lines.append(f"args = [{', '.join(toml_str(a) for a in args)}]")
        if srv.cwd:
            lines.append(f"cwd = {toml_str(srv.cwd)}")
    if srv.disabled:
        lines.append("disabled = true")
    for key in ("startup_timeout_sec", "tool_timeout_sec"):
        value = getattr(srv, key)
        if key == "tool_timeout_sec" and value is None:
            value = srv.timeout
        if value is not None:
            if type(value) not in (int, float) or not 0 < value < float("inf"):
                return None, [f"Invalid {key}"], False
            lines.append(f"{key} = {value}")
    if srv.tool_deny:
        lines.append(f"disabled_tools = [{', '.join(toml_str(x) for x in srv.tool_deny)}]")

    if not url and srv.env:
        env_out: dict[str, str] = {}
        for k, v in srv.env.items():
            if ref := _normalize_placeholder_ref(v):
                env_out[k] = ref
            elif INPUT_PLACEHOLDER_RE.match(v):
                env_out[k] = v
                notes.append(f"input_placeholder_requires_rebinding: '{k}' in '{srv.name}'")
            elif redact_secrets and is_secret_kv(k, v):
                env_out[k] = _format_env_ref(k)
            else:
                env_out[k] = v
                has_lit = has_lit or is_secret_kv(k, v)
        if env_out:
            lines.append("")
            lines.append(f"[{arr_name}.env]")
            for k, v in env_out.items():
                lines.append(f"{toml_key(k)} = {toml_str(v)}")

    if url and srv.headers:
        api_key_env: str | None = None
        api_key_is_bearer = True
        extra_hdrs: dict[str, str] = {}
        for hk, hv in srv.headers.items():
            bm, em = BEARER_ENV_RE.match(hv), ENV_PLACEHOLDER_RE.match(hv)
            if hk.lower() == "authorization" and bm:
                api_key_env = bm.group(1)
                api_key_is_bearer = True
            elif hk.lower() == "authorization" and em:
                api_key_env = em.group(1)
                api_key_is_bearer = False
            elif hk.lower() == "authorization" and redact_secrets and "${input:" not in hv:
                binding = srv.header_binding(hk, hv)
                bm2 = BEARER_ENV_RE.match(binding)
                em2 = ENV_PLACEHOLDER_RE.match(binding)
                api_key_is_bearer = bool(bm2)
                api_key_env = (bm2 or em2).group(1) if (bm2 or em2) else _env_var_token(f"{srv.name}_API_KEY")
            elif redact_secrets and "${input:" not in hv:
                extra_hdrs[hk] = srv.header_binding(hk, hv)
            else:
                extra_hdrs[hk] = hv
                has_lit = has_lit or is_secret_kv(hk, hv)
        if api_key_env:
            lines.append("")
            lines.append(f"[{arr_name}.auth]")
            lines.append('type = "static"')
            lines.append(f"api_key_env = {toml_str(api_key_env)}")
            if not api_key_is_bearer:
                lines.append('api_key_format = "{token}"')
        if extra_hdrs:
            lines.append("")
            lines.append(f"[{arr_name}.headers]")
            for k, v in extra_hdrs.items():
                lines.append(f"{toml_key(k)} = {toml_str(v)}")

    return "\n".join(lines) + "\n", notes, has_lit
