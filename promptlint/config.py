"""Configuration loading (OZ-012, OZ-034..036)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import Severity

try:  # Python >= 3.11
    import tomllib as _toml  # type: ignore
except ImportError:  # pragma: no cover - depends on interpreter
    _toml = None  # type: ignore

RC_NAME = ".promptlintrc.json"
_KNOWN_KEYS = {"rules", "include", "exclude", "max_tokens", "extends", "custom_rules", "plugins"}
_MAX_EXTENDS_DEPTH = 10


class ConfigError(Exception):
    """Raised for invalid configuration; the CLI maps it to exit code 2."""


@dataclass
class RuleSetting:
    enabled: bool = True
    severity: Optional[Severity] = None
    options: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Config:
    rules: Dict[str, RuleSetting] = field(default_factory=dict)
    include: List[str] = field(default_factory=list)
    exclude: List[str] = field(default_factory=list)
    max_tokens: Optional[int] = None
    source: Optional[str] = None
    #: normalized ``custom_rules`` entries (plain dicts, so the config stays picklable/hashable)
    custom_rules: List[Dict[str, Any]] = field(default_factory=list)
    #: plugin module names to import
    plugins: List[str] = field(default_factory=list)
    #: ``extends`` references as written (informational)
    extends: List[str] = field(default_factory=list)
    #: directory plugin modules may be imported from (the config file's directory)
    base_dir: Optional[str] = None
    #: effective tokenizer, "heuristic" or "tiktoken" (set by the CLI, OZ-040)
    tokenizer: str = "heuristic"

    def setting(self, rule_id: str) -> RuleSetting:
        return self.rules.get(rule_id, RuleSetting())

    @classmethod
    def from_dict(cls, data: Dict[str, Any], source: Optional[str] = None,
                  _stack: Tuple[str, ...] = ()) -> "Config":
        from . import plugins as _plugins
        from .rules import get_rule

        where = source or "config"
        if not isinstance(data, dict):
            raise ConfigError("%s: configuration must be an object" % where)
        unknown = set(data) - _KNOWN_KEYS
        if unknown:
            raise ConfigError("%s: unknown key(s): %s" % (where, ", ".join(sorted(unknown))))
        cfg = cls(source=source)
        base_dir = Path(source).resolve().parent if source and not source.startswith("<") else None  # "<preset ...>" is not a path
        if base_dir is not None:
            cfg.base_dir = str(base_dir)

        # 1. extends: later entries win over earlier ones; this file wins over all of them
        ext = data.get("extends", [])
        if isinstance(ext, str):
            ext = [ext]
        if not isinstance(ext, list) or not all(isinstance(v, str) and v for v in ext):
            raise ConfigError("%s: 'extends' must be a string or a list of strings" % where)
        cfg.extends = list(ext)
        for ref in ext:
            cfg._merge(_resolve_extends(ref, base_dir, _stack, where))

        # 2. plain lists / scalars
        for key in ("include", "exclude"):
            if key in data:
                val = data[key]
                if not isinstance(val, list) or not all(isinstance(v, str) for v in val):
                    raise ConfigError("%s: '%s' must be a list of strings" % (where, key))
                setattr(cfg, key, list(val))
        if "max_tokens" in data:
            mt = data["max_tokens"]
            if isinstance(mt, bool) or not isinstance(mt, int) or mt <= 0:
                raise ConfigError("%s: 'max_tokens' must be a positive integer" % where)
            cfg.max_tokens = mt

        # 3. plugins and custom rules (before 'rules' so those may refer to them)
        if "plugins" in data:
            pl = data["plugins"]
            if not isinstance(pl, list) or not all(isinstance(v, str) and v.strip() for v in pl):
                raise ConfigError("%s: 'plugins' must be a list of module names" % where)
            for name in pl:
                if name not in cfg.plugins:
                    cfg.plugins.append(name)
        try:
            if "custom_rules" in data:
                own = _plugins.normalize_custom_rules(
                    data["custom_rules"], where, reserved=[c["id"] for c in cfg.custom_rules])
                ids = {c["id"].upper() for c in own}
                cfg.custom_rules = [c for c in cfg.custom_rules if c["id"].upper() not in ids] + own
            _plugins.extra_rules(cfg.plugins, cfg.custom_rules, cfg.base_dir)  # validates + registers
        except _plugins.PluginError as exc:
            raise ConfigError(str(exc)) from None

        # 4. per-rule settings
        rules = data.get("rules", {})
        if not isinstance(rules, dict):
            raise ConfigError("%s: 'rules' must be an object" % where)
        for key, value in rules.items():
            rule = get_rule(key)
            if rule is None:
                raise ConfigError("%s: unknown rule %r" % (where, key))
            options: Dict[str, Any] = {}
            if isinstance(value, (list, tuple)):
                if not value or len(value) > 2:
                    raise ConfigError("%s: rule %s: expected [severity] or [severity, options]" % (where, rule.id))
                level = value[0]
                if len(value) == 2:
                    if not isinstance(value[1], dict):
                        raise ConfigError("%s: rule %s: options must be an object" % (where, rule.id))
                    options = dict(value[1])
            else:
                level = value
            if isinstance(level, str) and level.strip().lower() == "off":
                cfg.rules[rule.id] = RuleSetting(enabled=False, options=options)
                continue
            try:
                sev = Severity.parse(level)
            except ValueError:
                raise ConfigError("%s: rule %s: invalid severity %r" % (where, rule.id, level)) from None
            cfg.rules[rule.id] = RuleSetting(True, sev, options)
        return cfg

    def _merge(self, base: "Config") -> None:
        for rid, st in base.rules.items():
            self.rules[rid] = RuleSetting(st.enabled, st.severity, dict(st.options))
        if base.include:
            self.include = list(base.include)
        if base.exclude:
            self.exclude = list(base.exclude)
        if base.max_tokens is not None:
            self.max_tokens = base.max_tokens
        ids = {c["id"].upper() for c in base.custom_rules}
        self.custom_rules = [c for c in self.custom_rules if c["id"].upper() not in ids] \
            + [dict(c) for c in base.custom_rules]
        for name in base.plugins:
            if name not in self.plugins:
                self.plugins.append(name)


def _resolve_extends(ref: str, base_dir: Optional[Path], stack: Tuple[str, ...], where: str) -> Config:
    from .presets import PREFIX, preset_data, preset_names

    if ref.startswith(PREFIX):
        try:
            return Config.from_dict(preset_data(ref), "<preset %s>" % ref)
        except KeyError:
            raise ConfigError("%s: unknown preset %r (available: %s)"
                              % (where, ref, ", ".join(preset_names()))) from None
    path = Path(ref).expanduser()
    if not path.is_absolute():
        path = (base_dir or Path.cwd()) / path
    if not path.is_file():
        raise ConfigError("%s: extended config not found: %s" % (where, ref))
    if len(stack) >= _MAX_EXTENDS_DEPTH:
        raise ConfigError("%s: 'extends' chain is deeper than %d" % (where, _MAX_EXTENDS_DEPTH))
    return _load_file(path, stack, required=True)  # type: ignore[return-value]


def _load_file(path: Path, stack: Tuple[str, ...], required: bool) -> Optional[Config]:
    key = str(path.resolve())
    if key in stack:
        raise ConfigError("circular 'extends': %s" % " -> ".join(list(stack) + [key]))
    stack = stack + (key,)
    if path.suffix.lower() == ".toml":
        return _read_toml(path, required, stack)
    return _read_json(path, stack)


def _read_json(path: Path, stack: Tuple[str, ...] = ()) -> Config:
    if not stack:
        stack = (str(path.resolve()),)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigError("%s: cannot read config: %s" % (path, exc)) from None
    return Config.from_dict(data, str(path), stack)


def _read_toml(path: Path, required: bool, stack: Tuple[str, ...] = ()) -> Optional[Config]:
    if _toml is None:
        if required:
            raise ConfigError("%s: TOML config needs Python >= 3.11 (use .promptlintrc.json)" % path)
        return None
    if not stack:
        stack = (str(path.resolve()),)
    try:
        with open(str(path), "rb") as fh:
            data = _toml.load(fh)
    except (OSError, ValueError) as exc:
        raise ConfigError("%s: cannot read config: %s" % (path, exc)) from None
    section = data.get("tool", {}).get("promptlint")
    if section is None:
        if required:
            raise ConfigError("%s: no [tool.promptlint] table" % path)
        return None
    return Config.from_dict(section, str(path), stack)


def load_config(explicit: Optional[str] = None, start: Optional[Path] = None) -> Config:
    """Load an explicit config file, or discover one walking up from ``start``."""
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            raise ConfigError("config file not found: %s" % explicit)
        cfg = _load_file(p, (), required=True)
        assert cfg is not None
        return cfg
    here = (start or Path.cwd()).resolve()
    for d in [here] + list(here.parents):
        rc = d / RC_NAME
        if rc.is_file():
            return _read_json(rc)
        pp = d / "pyproject.toml"
        if pp.is_file():
            cfg = _read_toml(pp, False)
            if cfg is not None:
                return cfg
    return Config()
