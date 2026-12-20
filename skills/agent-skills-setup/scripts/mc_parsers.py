from __future__ import annotations
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import mc_fs_safety as _FS  # noqa: E402
sha256_bytes = _FS.sha256_bytes
sha256_prefix = _FS.sha256_prefix
slugify = _FS.slugify

D = chr(36)  # "$" placeholder prefix to keep template syntax intact

SENSITIVE_KEY_RE = re.compile(
    r"(?:api[_-]?key|secret|token|password|passwd|pwd|auth|bearer|credential|"
    r"private[_-]?key|access[_-]?key|client[_-]?secret|dsn|connection[_-]?string|"
    r"database[_-]?url|postgres[_-]?url|mysql[_-]?url|redis[_-]?url|mongo[_-]?url|"
    r"webhook|cookie|session|pat\b)",
    re.IGNORECASE,
)
SECRET_VALUE_RE = re.compile(
    r"(?:^sk-[A-Za-z0-9_-]{8,}|^gh[pousr]_[A-Za-z0-9_]{8,}|^github_pat_[A-Za-z0-9_]{10,}|"
    r"^xox[baprs]-[A-Za-z0-9-]{8,}|^AIza[0-9A-Za-z_-]{16,}|^AKIA[0-9A-Z]{12,}|"
    r"^Bearer\s+(?!\$\{)\S+|[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@)"
)
PY_ENV_LOOKUP_RE = re.compile(
    r"""os\.(?:environ\[(['"])[A-Za-z_][A-Za-z0-9_]*\1\]|(?:getenv|environ\.get)\((['"])[A-Za-z_][A-Za-z0-9_]*\2\))"""
)
ENV_PLACEHOLDER_RE = re.compile(r"^\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}$")
INPUT_PLACEHOLDER_RE = re.compile(r"^\$\{input:([A-Za-z0-9_.-]+)\}$")
BEARER_ENV_RE = re.compile(r"^Bearer\s+\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}$", re.IGNORECASE)
URL_USERINFO_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@(.*)$")
URL_QUERY_SECRET_RE = re.compile(r"([?&](?:token|api_key|apikey|key|secret|password|access_token)=)([^&#\s]+)", re.IGNORECASE)
ARG_SECRET_FLAG_RE = re.compile(r"--?(?:api[-_]?key|token|secret|password|auth[-_]?token|authorization|auth|header|headers)", re.IGNORECASE)
ARG_SECRET_RE = re.compile(
    r"^(--?(?:api[-_]?key|token|secret|password|auth[-_]?token|authorization|auth|header|headers)=)(.+)$",
    re.IGNORECASE,
)
HEADER_LITERAL_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*)[ \t]*:[ \t]*(\S.*)$")
HEADER_SECRET_KEYS = frozenset({
    "authorization", "proxy-authorization", "x-api-key", "api-key", "api_key",
    "access-token", "access_token", "auth-token", "auth_token", "token", "secret",
    "password", "credential", "cookie",
})
INLINE_SECRET_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{8,}|"
    r"github_pat_[A-Za-z0-9_]{10,}|xox[baprs]-[A-Za-z0-9-]{8,}|"
    r"AIza[0-9A-Za-z_-]{16,}|AKIA[0-9A-Z]{12,})(?![A-Za-z0-9_-])"
)
BEARER_LITERAL_RE = re.compile(r"\bBearer\s+(?!" + re.escape(D + "{") + r")[^\s'\"\x60]+")
SECTION_RE = re.compile(
    r"<!-- agent-skills-setup:begin id=([A-Za-z0-9_.:-]+) sha256=([0-9a-f]+) -->\n"
    r"(.*?)<!-- agent-skills-setup:end id=\1 -->\n?",
    re.DOTALL,
)

GRANT_KEYS = frozenset({"alwaysAllow", "autoApprove", "trust", "trusted", "approvedTools", "approval_policy"})

def _consume_json_string(text: str, start: int) -> int:
    i, n, esc = start + 1, len(text), False
    while i < n:
        ch = text[i]
        i += 1
        if esc:
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == '"':
            break
    return i


def strip_jsonc(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            end = _consume_json_string(text, i)
            out.append(text[i:end])
            i = end
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] not in "\r\n":
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] in "\r\n":
                    out.append(text[i])
                i += 1
            i += 2
        else:
            out.append(ch)
            i += 1
    cleaned = "".join(out)
    res: list[str] = []
    i, m = 0, len(cleaned)
    while i < m:
        ch = cleaned[i]
        if ch == '"':
            end = _consume_json_string(cleaned, i)
            res.append(cleaned[i:end])
            i = end
        elif ch == ",":
            j = i + 1
            while j < m and cleaned[j] in " \t\r\n":
                j += 1
            if j >= m or cleaned[j] not in "]}":
                res.append(ch)
            i += 1
        else:
            res.append(ch)
            i += 1
    return "".join(res)


def load_jsonc(text: str) -> Any:
    s = strip_jsonc(text).strip()
    return json.loads(s) if s else {}


def _load_json_dict(raw: Path | bytes | str) -> dict[str, Any]:
    text = raw.read_text(encoding="utf-8") if isinstance(raw, Path) else (raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    loaded = load_jsonc(text)
    return loaded if isinstance(loaded, dict) else {}


def split_globs(raw: Any) -> list[str]:
    if raw is None or raw is False:
        return []
    if isinstance(raw, list):
        return [g for item in raw for g in split_globs(item)]
    s = str(raw).strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        s = s[1:-1].strip()
    if not s:
        return []
    parts, buf, depth, q = [], [], 0, None
    for ch in s:
        if q:
            if ch == q:
                q = None
            else:
                buf.append(ch)
        elif ch in ('"', "'"):
            q = ch
        elif ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            if tok := "".join(buf).strip():
                parts.append(tok)
            buf = []
        else:
            buf.append(ch)
    if tail := "".join(buf).strip():
        parts.append(tail)
    return parts


def strip_yaml_comment(value: str) -> str:
    quote, escaped = None, False
    for i, ch in enumerate(value):
        prev = value[i - 1] if i else ""
        if quote:
            if escaped:
                escaped = False
            elif quote == '"' and ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
        elif ch == "#" and (not i or prev.isspace()):
            return value[:i].rstrip()
        elif ch in ("'", '"') and (not i or prev.isspace() or prev in "[,{:"):
            quote = ch
    return value.rstrip()


def parse_scalar_yaml(val: str) -> Any:
    v = strip_yaml_comment(val).strip()
    if not v:
        return ""
    if v in ("true", "True"):
        return True
    if v in ("false", "False"):
        return False
    if v in ("null", "None", "~"):
        return None
    if v.startswith("[") and v.endswith("]"):
        return split_globs(v[1:-1]) if v[1:-1].strip() else []
    if v.startswith('"') and v.endswith('"'):
        return re.sub(r'\\(["\\])', r'\1', v[1:-1])
    if v.startswith("'") and v.endswith("'"):
        return v[1:-1]
    return int(v) if re.fullmatch(r"-?\d+", v) else v


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    # A UTF-8 signature is outside the document, not part of its first
    # delimiter. Keep an unrecognized/plain document byte-for-byte as before.
    document = text.removeprefix("\ufeff")
    if not document.startswith("---"):
        return {}, text
    lines = document.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    # A literal or folded YAML field can contain an indented "---" as data.
    # Only a closing marker at column zero ends the frontmatter.
    end_idx = next((i for i in range(1, len(lines)) if lines[i].rstrip(" \t\r\n") == "---"), None)
    if end_idx is None:
        return {}, text
    body = "".join(lines[end_idx + 1 :]).lstrip("\r\n")
    meta: dict[str, Any] = {}
    cur_key: str | None = None
    cur_list: list[Any] | None = None
    cur_folded: list[str] | None = None
    for raw_line in lines[1:end_idx]:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if cur_folded is not None and cur_key is not None:
            if indent > 0:
                cur_folded.append(stripped)
                continue
            meta[cur_key] = " ".join(cur_folded)
            cur_folded = None
        # A block sequence used as a mapping value may start at the same
        # column as its key. Recognize it only for a pending list, not
        # after an unrelated scalar field.
        if stripped.startswith("- ") and cur_key is not None and (indent > 0 or cur_list is not None):
            if cur_list is None:
                cur_list = meta[cur_key] = []
            cur_list.append(parse_scalar_yaml(stripped[2:]))
            continue
        if ":" in raw_line and indent == 0:
            key, rest = raw_line.split(":", 1)
            cur_key, cur_list = key.strip(), None
            rs = strip_yaml_comment(rest).strip()
            if rs in (">", ">-", "|", "|-"):
                cur_folded, meta[cur_key] = [], ""
            elif rs == "":
                cur_list = meta[cur_key] = []
            else:
                meta[cur_key] = parse_scalar_yaml(rs)
    if cur_folded is not None and cur_key is not None:
        meta[cur_key] = " ".join(cur_folded)
    return meta, body


def yaml_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_frontmatter(meta: dict[str, Any], body: str) -> str:
    lines = ["---"]
    for k, v in meta.items():
        if v is None:
            continue
        if isinstance(v, bool):
            lines.append(f"{k}: {'true' if v else 'false'}")
        elif isinstance(v, list):
            if v:
                lines.append(f"{k}:")
                lines.extend(f"  - {yaml_quote(str(x))}" for x in v)
        elif isinstance(v, (int, float)):
            lines.append(f"{k}: {v}")
        else:
            sv = str(v)
            q = any(c in sv for c in '*?[]{}:,#&!|>%@`"') or sv != sv.strip()
            lines.append(f"{k}: {yaml_quote(sv) if q else sv}")
    lines.append("---")
    return "\n".join(lines) + "\n" + (body if body.endswith("\n") else body + "\n")


def _double_newline_sep(existing: str) -> str:
    return "" if existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")


def merge_markdown_section(existing: str, section_id: str, body: str) -> tuple[str, str]:
    stripped = body.strip()
    norm_body = stripped + "\n"
    digest = sha256_bytes(norm_body.encode("utf-8"))[:12]
    for match in SECTION_RE.finditer(existing):
        if match.group(1) != section_id:
            continue
        if match.group(2) != digest:
            return existing, "conflict"
        actual = sha256_bytes((match.group(3).strip() + "\n").encode("utf-8"))[:12]
        return existing, "noop" if actual == digest else "conflict"
    if stripped and stripped == existing.strip():
        return existing, "noop"
    block = f"<!-- agent-skills-setup:begin id={section_id} sha256={digest} -->\n{norm_body}<!-- agent-skills-setup:end id={section_id} -->\n"
    return (block if not existing else existing + _double_newline_sep(existing) + block), "added"


BENIGN_ENV_KEYS = frozenset({
    "NODE_ENV", "ENVIRONMENT", "ENV", "PATH", "PORT", "HOST", "HOSTNAME",
    "LOG_LEVEL", "DEBUG", "RUST_LOG", "PYTHONPATH", "PYTHONUNBUFFERED",
    "NODE_OPTIONS", "LANG", "LC_ALL", "TZ", "NO_COLOR", "FORCE_COLOR",
    "CI", "TMPDIR", "TMP", "TEMP",
})


def _env_var_token(raw: str) -> str:
    return slugify(raw).upper().replace("-", "_")


def _is_env_or_input_placeholder(value: str) -> bool:
    return bool(ENV_PLACEHOLDER_RE.match(value) or INPUT_PLACEHOLDER_RE.match(value))


def _looks_like_placeholder(v: Any) -> bool:
    return isinstance(v, str) and bool(_is_env_or_input_placeholder(v) or BEARER_ENV_RE.match(v))


def _format_env_ref(var_name: str, *, vscode: bool = False) -> str:
    return f"${{env:{var_name}}}" if vscode else f"${{{var_name}}}"


def _normalize_placeholder_ref(value: str, *, vscode: bool = False, allow_bearer: bool = False) -> str | None:
    if allow_bearer and (bm := BEARER_ENV_RE.match(value)):
        return f"Bearer {_format_env_ref(bm.group(1), vscode=vscode)}"
    if em := ENV_PLACEHOLDER_RE.match(value):
        return _format_env_ref(em.group(1), vscode=vscode)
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
        found.append({"name": "url_password", "sha256_prefix": sha256_prefix(m.group(3))})
        redacted = f"{m.group(1)}{m.group(2)}:${{URL_PASSWORD}}@{m.group(4)}"

    def _q_repl(match: re.Match[str]) -> str:
        prefix, val = match.group(1), match.group(2)
        if _is_env_or_input_placeholder(val):
            return match.group(0)
        pname = prefix[1:-1]
        found.append({"name": f"url_query:{pname}", "sha256_prefix": sha256_prefix(val)})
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
                found.append({"name": f"arg:{fk}", "sha256_prefix": sha256_prefix(arg)})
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
            found.append({"name": f"arg:{fk}", "sha256_prefix": sha256_prefix(hl.group(2))})
            redacted_args.append(f"{hl.group(1)}:{D}{{{fk}}}")
            continue
        if (m := ARG_SECRET_RE.match(arg)) and not _is_placeholder_arg_value(m.group(2)):
            fk = _env_var_token(m.group(1).rstrip("=").lstrip("-"))
            found.append({"name": f"arg:{fk}", "sha256_prefix": sha256_prefix(m.group(2))})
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
                found.append({"name": f"arg[{idx}]", "sha256_prefix": sha256_prefix(arg)})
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
            secrets.append({"name": key, "sha256_prefix": sha256_prefix(unq)})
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
        items.extend({"name": k, "sha256_prefix": sha256_prefix(v)} for k, v in sorted(self.env.items()) if is_secret_kv(k, v))
        items.extend({"name": f"header:{k}", "sha256_prefix": sha256_prefix(v)} for k, v in sorted(self.headers.items()) if v and not _looks_like_placeholder(v))
        return bool(items), items

    def resolved_url_and_args(self, redact_secrets: bool) -> tuple[str | None, list[str]]:
        url_val = inspect_url_secrets(self.url)[0] if (redact_secrets and self.url) else self.url
        args_val = inspect_args_secrets(self.args)[0] if redact_secrets else list(self.args)
        return url_val, args_val

    def comparison_signature(self, redact_secrets: bool = False) -> dict[str, Any]:
        url_val, args_val = self.resolved_url_and_args(redact_secrets)
        norm_env = {
            k: (_normalize_placeholder_ref(v) or (f"${{{k}}}" if (redact_secrets and is_secret_kv(k, v)) else f"val:{sha256_prefix(v)}"))
            for k, v in sorted(self.env.items())
        }
        norm_hdr = {
            k: (_normalize_placeholder_ref(v, allow_bearer=True) or (self.header_binding(k, v) if redact_secrets else f"val:{sha256_prefix(v)}"))
            for k, v in sorted(self.headers.items())
        }
        norm_url: str | None = None
        if url_val:
            r_url, u_sec = inspect_url_secrets(url_val)
            norm_url = f"{r_url}#{sha256_prefix(url_val)}" if u_sec else vscode_env(url_val)
        return {
            "transport": self.transport, "command": self.command, "cwd": self.cwd,
            "args": [vscode_env(f"sec:{sha256_prefix(a)}" if SECRET_VALUE_RE.search(a) else a) for a in args_val],
            "url": norm_url, "env": norm_env, "headers": norm_hdr, "disabled": self.disabled, "knob_only": self.knob_only,
            "tool_allow": sorted(self.tool_allow), "tool_deny": sorted(self.tool_deny),
            "startup_timeout_sec": self.startup_timeout_sec,
            "tool_timeout_sec": self.tool_timeout_sec if self.tool_timeout_sec is not None else self.timeout,
        }


def normalize_mcp_entry(name: str, raw: dict[str, Any], source_style: str = "mcpServers") -> NormalizedMcp:
    grants = [k for k in raw if k in GRANT_KEYS]
    disabled = bool(raw.get("disabled", False) or raw.get("enabled", True) is False)

    if source_style == "opencode" or isinstance(raw.get("command"), list):
        cl = raw.get("command") or []
        cmd, args = (str(cl[0]), [str(x) for x in cl[1:]]) if cl else (None, [])
        url = raw.get("url")
        return NormalizedMcp(
            name=name, transport="http" if (raw.get("type") == "remote" or url) else "stdio",
            command=cmd, args=args, url=str(url) if url else None, cwd=raw.get("cwd"),
            env=_str_dict(raw.get("environment") or raw.get("env")), headers=_str_dict(raw.get("headers")),
            disabled=disabled, timeout=raw.get("timeout"), stripped_grants=grants, knob_only=not cmd and not url,
            source_profile="opencode" if source_style == "opencode" else "",
        )
    if isinstance(raw.get("command"), dict):
        cd = raw["command"]
        cmd = cd.get("path")
        return NormalizedMcp(
            name=name, transport="stdio", command=str(cmd) if cmd else None,
            args=[str(x) for x in (cd.get("args") or [])], cwd=raw.get("cwd"),
            env=_str_dict(cd.get("env") or raw.get("env")), headers=_str_dict(raw.get("headers")),
            disabled=disabled, stripped_grants=grants, knob_only=not cmd,
        )
    if source_style == "codex_toml":
        cmd, url = raw.get("command"), raw.get("url")
        env_d = {str(ev): f"${{{ev}}}" for ev in (raw.get("env_vars") or [])}
        env_d.update(_str_dict(raw.get("env")))
        hdrs = _str_dict(raw.get("http_headers") or raw.get("headers"))
        if raw.get("bearer_token_env_var"):
            hdrs.setdefault("Authorization", f"Bearer ${{{raw['bearer_token_env_var']}}}")
        hdrs.update({str(hk): f"${{{ev_n}}}" for hk, ev_n in (raw.get("env_http_headers") or {}).items()})
        return NormalizedMcp(
            name=name, transport="http" if url else "stdio", command=str(cmd) if cmd else None,
            args=[str(x) for x in (raw.get("args") or [])], url=str(url) if url else None, cwd=raw.get("cwd"),
            env=env_d, headers=hdrs, disabled=disabled,
            startup_timeout_sec=raw.get("startup_timeout_sec"), tool_timeout_sec=raw.get("tool_timeout_sec"),
            tool_allow=[str(x) for x in (raw.get("enabled_tools") or [])],
            tool_deny=[str(x) for x in (raw.get("disabled_tools") or [])],
            stripped_grants=grants, knob_only=not cmd and not url,
        )

    cmd, url = raw.get("command"), raw.get("httpUrl") or raw.get("serverUrl") or raw.get("url")
    rt = str(raw.get("type") or raw.get("transport") or "").lower()
    transport = ("sse" if (rt == "sse" or (not rt and "httpUrl" not in raw and str(url).rstrip("/").endswith("/sse"))) else "http") if url else "stdio"
    return NormalizedMcp(
        name=name, transport=transport, command=str(cmd) if cmd else None,
        args=[str(x) for x in (raw.get("args") or [])], url=str(url) if url else None, cwd=raw.get("cwd"),
        env={str(k): (_normalize_placeholder_ref(str(v)) or str(v)) for k, v in (raw.get("env") or {}).items()},
        headers={str(k): (_normalize_placeholder_ref(str(v), allow_bearer=True) or str(v)) for k, v in (raw.get("headers") or {}).items()},
        disabled=disabled, timeout=raw.get("timeout") if raw.get("timeout") is not None else raw.get("timeoutSeconds"),
        startup_timeout_sec=raw.get("startup_timeout_sec"), tool_timeout_sec=raw.get("tool_timeout_sec"),
        tool_allow=[str(x) for x in (raw.get("includeTools") or raw.get("enabledTools") or raw.get("allowedTools") or [])],
        tool_deny=[str(x) for x in (raw.get("excludeTools") or raw.get("disabledTools") or [])],
        stripped_grants=grants, knob_only=not cmd and not url and any(k in raw for k in ("enabled", "disabled", "exposeTools")),
    )


class UnrepresentableMcpServer(Exception):
    """Defer if the target cannot preserve source restrictions."""


def vscode_env(value: str) -> str:
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", r"${env:\1}", value)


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
    url, args = srv.resolved_url_and_args(redact_secrets)
    if vs:
        args = [vscode_env(arg) for arg in args]
        url = vscode_env(url) if url else url

    env_out: dict[str, str] = {}
    for k, v in srv.env.items():
        if ref := _normalize_placeholder_ref(v, vscode=vs):
            env_out[k] = ref
        elif INPUT_PLACEHOLDER_RE.match(v):
            if not vs:
                notes.append(f"VS Code ${{input:...}} in '{k}' requires rebinding on {target_style}")
            env_out[k] = v
        elif redact_secrets and is_secret_kv(k, v):
            env_out[k] = _format_env_ref(k, vscode=vs)
        else:
            env_out[k] = v

    hdr_out: dict[str, str] = {}
    for k, v in srv.headers.items():
        if ref := _normalize_placeholder_ref(v, vscode=vs, allow_bearer=True):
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
