"""Custom regex rules (OZ-035) and rule plugins (OZ-036).

Rule sources, in order: built-in ``ALL_RULES``; entry points of the group ``promptlint.rules``
(installed packages); modules named in the config's ``plugins`` list; config ``custom_rules``.

A plugin module (or entry point target) provides rules in any of these ways:

* a module-level ``RULES`` list of ``Rule`` instances (or ``Rule`` subclasses);
* a ``register(registry)`` function that calls ``registry.add(rule)``;
* an entry point that resolves directly to a list, a ``Rule`` or a ``register`` callable.

Plugins execute arbitrary code: only enable plugins you trust.
"""
from __future__ import annotations

import importlib
import importlib.metadata
import json
import re
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .models import Diagnostic, Prompt, Severity
from .rules import ALL_RULES, EXTRA_RULES, RULES_BY_ID
from .rules.base import Rule

GROUP = "promptlint.rules"
_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
_FLAGS = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "x": re.VERBOSE}
_MAX_MATCHES = 1000


class PluginError(Exception):
    """Invalid plugin or custom rule (the config loader maps it to a ConfigError, exit 2)."""


# --- custom regex rules -----------------------------------------------------------------------
class CustomRule(Rule):
    """A rule defined in the config: every non-empty regex match is a finding."""

    def __init__(self, rid: str, pattern: "re.Pattern[str]", message: str, severity: Severity,
                 description: str = "") -> None:
        self.id = rid
        self.name = rid.lower()
        self.pattern = pattern
        self.message = message
        self.default_severity = severity
        self.description = description or message
        self.rationale = "Custom rule from the promptlint configuration."
        self.bad = pattern.pattern
        self.good = "(text that does not match the pattern)"
        self.options = {}

    def check(self, prompt: Prompt, options: Optional[Dict[str, Any]] = None) -> List[Diagnostic]:
        out: List[Diagnostic] = []
        for m in self.pattern.finditer(prompt.text):
            if m.end() == m.start():
                continue
            msg = self.message.replace("{match}", m.group(0)[:80])
            out.append(self.make(prompt, m.start(), m.end(), msg))
            if len(out) >= _MAX_MATCHES:
                break
        return out


def _parse_flags(value: Any, where: str) -> int:
    if value in (None, ""):
        return 0
    items = list(value) if isinstance(value, (list, tuple)) else list(str(value))
    flags = 0
    for f in items:
        key = str(f).strip().lower()
        if not key:
            continue
        if key not in _FLAGS:
            raise PluginError("%s: unknown regex flag %r (use i, m, s, x)" % (where, f))
        flags |= _FLAGS[key]
    return flags


def normalize_custom_rules(entries: Any, source: str = "config",
                           reserved: Iterable[str] = ()) -> List[Dict[str, Any]]:
    """Validate raw ``custom_rules`` entries; returns normalized plain dicts (ids assigned)."""
    if not isinstance(entries, list):
        raise PluginError("%s: 'custom_rules' must be a list" % source)
    out: List[Dict[str, Any]] = []
    taken = {r.upper() for r in reserved}
    auto = 0
    for i, e in enumerate(entries):
        where = "%s: custom_rules[%d]" % (source, i)
        if not isinstance(e, dict):
            raise PluginError("%s: must be an object" % where)
        unknown = set(e) - {"id", "pattern", "message", "severity", "flags", "description"}
        if unknown:
            raise PluginError("%s: unknown key(s): %s" % (where, ", ".join(sorted(unknown))))
        pattern = e.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            raise PluginError("%s: 'pattern' must be a non-empty string" % where)
        rid = e.get("id")
        if rid is None:
            auto += 1
            rid = "CUSTOM-%03d" % auto
            while any(o["id"] == rid for o in out) or rid.upper() in taken:
                auto += 1
                rid = "CUSTOM-%03d" % auto
        if not isinstance(rid, str) or not _ID.match(rid):
            raise PluginError("%s: invalid id %r (letters, digits, '-' and '_'; must start with a letter)"
                              % (where, rid))
        if rid.upper() in RULES_BY_ID:
            raise PluginError("%s: id %s clashes with a built-in rule" % (where, rid))
        if any(o["id"].upper() == rid.upper() for o in out):
            raise PluginError("%s: duplicate id %s" % (where, rid))
        msg = e.get("message", "Matches custom pattern %r" % pattern)
        if not isinstance(msg, str) or not msg:
            raise PluginError("%s: 'message' must be a non-empty string" % where)
        try:
            sev = Severity.parse(e.get("severity", "warning"))
        except ValueError:
            raise PluginError("%s: invalid severity %r" % (where, e.get("severity"))) from None
        flags = _parse_flags(e.get("flags"), where)
        try:
            re.compile(pattern, flags)
        except re.error as exc:
            raise PluginError("%s (%s): invalid regular expression %r: %s" % (where, rid, pattern, exc)) from None
        flag_text = e.get("flags", "")
        flag_text = "".join(flag_text) if isinstance(flag_text, (list, tuple)) else str(flag_text or "")
        out.append({"id": rid, "pattern": pattern, "message": msg, "severity": sev.value,
                    "flags": flag_text.lower(), "description": str(e.get("description", ""))})
    return out


def build_custom_rules(entries: Iterable[Dict[str, Any]]) -> List[Rule]:
    rules: List[Rule] = []
    for e in entries:
        pat = re.compile(e["pattern"], _parse_flags(e.get("flags"), e["id"]))
        rules.append(CustomRule(e["id"], pat, e["message"], Severity.parse(e["severity"]),
                                e.get("description", "")))
    return rules


# --- plugins ----------------------------------------------------------------------------------
class RuleRegistry:
    """Passed to ``register(registry)``; plugins add their rules with :meth:`add`."""

    def __init__(self) -> None:
        self.rules: List[Rule] = []

    def add(self, rule: Any) -> None:
        self.rules.append(rule)

    register = add


def _as_rule(obj: Any, origin: str) -> Rule:
    if isinstance(obj, type):
        try:
            obj = obj()
        except Exception as exc:
            raise PluginError("%s: cannot instantiate rule class %s: %s" % (origin, obj.__name__, exc)) from None
    rid = getattr(obj, "id", None)
    if not isinstance(rid, str) or not _ID.match(rid) or not callable(getattr(obj, "check", None)):
        raise PluginError("%s: %r is not a rule (needs a valid string `id` and a `check(prompt, options)` method)"
                          % (origin, obj))
    for attr, default in (("name", rid.lower()), ("description", ""), ("rationale", ""), ("bad", ""),
                          ("good", "")):
        if not isinstance(getattr(obj, attr, None), str):
            try:
                setattr(obj, attr, default)
            except Exception:
                pass
    if not isinstance(getattr(obj, "default_severity", None), Severity):
        try:
            obj.default_severity = Severity.WARNING
        except Exception:
            pass
    if not isinstance(getattr(obj, "options", None), dict):
        try:
            obj.options = {}
        except Exception:
            pass
    if not hasattr(obj, "resolve_options"):
        obj.resolve_options = lambda options=None, _o=obj: dict(options or {})  # type: ignore[attr-defined]
    return obj


def _collect(obj: Any, origin: str) -> List[Rule]:
    """Rules offered by a module, list, rule or ``register`` callable."""
    found: List[Any] = []
    if isinstance(obj, (list, tuple)):
        found.extend(obj)
    elif hasattr(obj, "RULES") or hasattr(obj, "register"):
        rules = getattr(obj, "RULES", None)
        if rules is not None:
            if not isinstance(rules, (list, tuple)):
                raise PluginError("%s: RULES must be a list" % origin)
            found.extend(rules)
        reg = getattr(obj, "register", None)
        if callable(reg):
            registry = RuleRegistry()
            reg(registry)
            found.extend(registry.rules)
    elif callable(obj) and not isinstance(obj, type):
        registry = RuleRegistry()
        obj(registry)
        found.extend(registry.rules)
    else:
        found.append(obj)
    if not found and not (hasattr(obj, "RULES") or hasattr(obj, "register")) \
            and not isinstance(obj, (list, tuple)):
        raise PluginError("%s: exposes neither RULES nor register(registry)" % origin)
    return [_as_rule(o, origin) for o in found]


def load_plugin_module(name: str, base_dir: Optional[str] = None) -> List[Rule]:
    added = False
    if base_dir and base_dir not in sys.path:
        sys.path.insert(0, base_dir)
        added = True
    try:
        try:
            importlib.invalidate_caches()  # a plugin file may be newer than the finder cache
            mod = importlib.import_module(name)
        except ImportError as exc:
            raise PluginError("plugin %r cannot be imported: %s" % (name, exc)) from None
        except Exception as exc:
            raise PluginError("plugin %r failed to load: %s: %s" % (name, type(exc).__name__, exc)) from None
        if not (hasattr(mod, "RULES") or hasattr(mod, "register")):
            raise PluginError("plugin %r exposes neither RULES nor register(registry)" % name)
        try:
            return _collect(mod, "plugin %r" % name)
        except PluginError:
            raise
        except Exception as exc:
            raise PluginError("plugin %r failed to register: %s: %s" % (name, type(exc).__name__, exc)) from None
    finally:
        if added:
            try:
                sys.path.remove(base_dir)  # type: ignore[arg-type]
            except ValueError:
                pass


_entry_cache: Optional[List[Rule]] = None


def _entry_points() -> List[Any]:
    eps = importlib.metadata.entry_points()
    if hasattr(eps, "select"):
        return list(eps.select(group=GROUP))
    return list(eps.get(GROUP, []))  # Python 3.9


def entry_point_rules() -> List[Rule]:
    """Rules from installed packages (entry point group ``promptlint.rules``); broken ones warn."""
    global _entry_cache
    if _entry_cache is not None:
        return _entry_cache
    rules: List[Rule] = []
    seen = set(RULES_BY_ID)
    try:
        eps = _entry_points()
    except Exception:  # pragma: no cover - broken metadata
        eps = []
    for ep in eps:
        origin = "entry point %s" % getattr(ep, "name", "?")
        try:
            for r in _collect(ep.load(), origin):
                if r.id.upper() in seen:
                    warnings.warn("promptlint: %s: duplicate rule id %s ignored" % (origin, r.id), RuntimeWarning)
                    continue
                seen.add(r.id.upper())
                rules.append(r)
        except Exception as exc:
            warnings.warn("promptlint: %s failed to load: %s" % (origin, exc), RuntimeWarning)
    _entry_cache = rules
    return rules


_cache: Dict[Tuple[Any, ...], List[Rule]] = {}


def extra_rules(plugins: Iterable[str] = (), custom_rules: Iterable[Dict[str, Any]] = (),
                base_dir: Optional[str] = None) -> List[Rule]:
    """All non-built-in rules for a configuration (cached, registered in ``EXTRA_RULES``)."""
    plugins = tuple(plugins)
    custom = list(custom_rules)
    key = (plugins, json.dumps(custom, sort_keys=True), base_dir)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    rules = list(entry_point_rules())
    seen = {r.id.upper() for r in ALL_RULES} | {r.id.upper() for r in rules}
    for name in plugins:
        for r in load_plugin_module(name, base_dir):
            if r.id.upper() in seen:
                raise PluginError("plugin %r: rule id %s is already defined" % (name, r.id))
            seen.add(r.id.upper())
            rules.append(r)
    for r in build_custom_rules(custom):
        if r.id.upper() in seen:
            raise PluginError("custom rule id %s is already defined" % r.id)
        seen.add(r.id.upper())
        rules.append(r)
    for r in rules:
        EXTRA_RULES[r.id] = r
    _cache[key] = rules
    return rules


def rules_for(config: Any) -> List[Rule]:
    """Every rule that applies to ``config``: built-ins plus extras."""
    extras = extra_rules(getattr(config, "plugins", ()), getattr(config, "custom_rules", ()),
                         getattr(config, "base_dir", None))
    return list(ALL_RULES) + extras


def reset() -> None:
    """Forget cached plugin/custom rules (used by tests and ``--watch``)."""
    global _entry_cache
    _entry_cache = None
    _cache.clear()
    EXTRA_RULES.clear()


def fingerprint(config: Any) -> str:
    """Identify plugin code for the lint cache: rule ids plus the content hash of plugin files."""
    import hashlib

    h = hashlib.sha256()
    for r in rules_for(config)[len(ALL_RULES):]:
        h.update(r.id.encode())
        mod = sys.modules.get(type(r).__module__)
        f = getattr(mod, "__file__", None)
        if f and not isinstance(r, CustomRule):
            try:
                h.update(Path(f).read_bytes())
            except OSError:
                pass
    return h.hexdigest()
