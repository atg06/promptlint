"""Self-contained HTML report (OZ-038): one file, no external resources, light/dark theme,
per-file score cards, rule distribution chart (pure SVG/CSS), rule/severity filtering and the
offending source line for each finding."""
from __future__ import annotations

import datetime
from collections import Counter
from html import escape as _e
from pathlib import Path
from typing import Dict, List, Optional

from ..models import Diagnostic, FileResult, Severity
from ..score import FileScore, score_results

_MAX_LINE = 240
_RING = 2 * 3.141592653589793 * 26

_CSS = """
:root{color-scheme:light dark;--bg:#f6f7f9;--card:#fff;--fg:#1c2330;--muted:#5d6878;--line:#dfe3ea;
--accent:#3b5bdb;--good:#1f8a4c;--warn:#b26a00;--bad:#c92a2a;--info:#1c7ed6;--mark:#fff3bf;--code:#f1f3f5}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#10141b;--card:#181e28;--fg:#e6e9ef;
--muted:#9aa5b6;--line:#2a3342;--accent:#7c93ff;--good:#4cc27f;--warn:#f0a53a;--bad:#ff6b6b;--info:#5aa9ff;
--mark:#5c4b00;--code:#1f2632}}
:root[data-theme=dark]{--bg:#10141b;--card:#181e28;--fg:#e6e9ef;--muted:#9aa5b6;--line:#2a3342;--accent:#7c93ff;
--good:#4cc27f;--warn:#f0a53a;--bad:#ff6b6b;--info:#5aa9ff;--mark:#5c4b00;--code:#1f2632}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1040px;margin:0 auto;padding:24px 16px 64px}
header.top{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1{font-size:1.5rem;margin:0}h2{font-size:1.1rem;margin:28px 0 10px}
.muted{color:var(--muted)}.sub{font-size:.85rem}
button{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;
padding:4px 10px;cursor:pointer}button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.card .big{font-size:1.7rem;font-weight:700}.total{display:flex;align-items:center;gap:12px}
.ring{width:64px;height:64px;flex:none}.ring circle{fill:none;stroke-width:7}
.ring .bg{stroke:var(--line)}.ring .fg{stroke-linecap:round;transform:rotate(-90deg);transform-origin:50% 50%}
.ring text{font-size:17px;font-weight:700;fill:var(--fg);text-anchor:middle;dominant-baseline:central}
.s-good{color:var(--good)}.s-warn{color:var(--warn)}.s-bad{color:var(--bad)}
.ring .s-good{stroke:var(--good)}.ring .s-warn{stroke:var(--warn)}.ring .s-bad{stroke:var(--bad)}
.chart{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px}
.chart svg{width:100%;height:auto;display:block}
.chart text{font-size:12px;fill:var(--fg)}.chart .cnt{fill:var(--muted)}
.bar{cursor:pointer}.bar rect.b{opacity:.9}.bar:hover rect.b{opacity:1}
.bar.off{opacity:.3}
.sev-error{fill:var(--bad)}.sev-warning{fill:var(--warn)}.sev-info{fill:var(--info)}
.filters{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:8px 0}
.chip{border-radius:999px;font-size:.8rem;padding:2px 10px}
.chip[aria-pressed=false]{opacity:.45;text-decoration:line-through}
details.file{background:var(--card);border:1px solid var(--line);border-radius:12px;margin:12px 0;overflow:hidden}
details.file>summary{display:flex;align-items:center;gap:12px;padding:12px 14px;cursor:pointer;list-style:none}
details.file>summary::-webkit-details-marker{display:none}
.fname{font-weight:600;word-break:break-all;flex:1}
.badge{font-weight:700;border:1px solid currentColor;border-radius:8px;padding:1px 8px;white-space:nowrap}
ul.diags{list-style:none;margin:0;padding:0;border-top:1px solid var(--line)}
li.diag{padding:10px 14px;border-bottom:1px solid var(--line)}li.diag:last-child{border-bottom:0}
li.diag[hidden]{display:none}
.head{display:flex;gap:10px;flex-wrap:wrap;align-items:baseline}
.pos{font-family:ui-monospace,Menlo,Consolas,monospace;color:var(--muted)}
.sev{font-weight:700;text-transform:uppercase;font-size:.72rem;letter-spacing:.04em}
.sev.error{color:var(--bad)}.sev.warning{color:var(--warn)}.sev.info{color:var(--info)}
.rid{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.8rem;color:var(--muted)}
pre.src{margin:6px 0 0;padding:6px 10px;background:var(--code);border-radius:6px;overflow-x:auto;
font:13px/1.45 ui-monospace,Menlo,Consolas,monospace;white-space:pre-wrap;word-break:break-word}
pre.src .ln{color:var(--muted);user-select:none;margin-right:10px}
pre.src mark{background:var(--mark);color:inherit;border-radius:3px;padding:0 1px;
text-decoration:underline wavy var(--bad)}
.hint{margin-top:4px;font-size:.85rem;color:var(--muted)}
.clean{padding:10px 14px;border-top:1px solid var(--line);color:var(--good)}
footer{margin-top:32px;color:var(--muted);font-size:.8rem}
"""

_JS = """
(function(){
var root=document.documentElement,tb=document.getElementById('theme');
if(tb){tb.hidden=false;tb.addEventListener('click',function(){
var dark=root.getAttribute('data-theme')?root.getAttribute('data-theme')==='dark'
:window.matchMedia('(prefers-color-scheme: dark)').matches;
root.setAttribute('data-theme',dark?'light':'dark');});}
var off={};
function apply(){
var items=document.querySelectorAll('li.diag');
for(var i=0;i<items.length;i++){var li=items[i];
li.hidden=!!(off['r:'+li.getAttribute('data-rule')]||off['s:'+li.getAttribute('data-sev')]);}
var files=document.querySelectorAll('details.file');
for(var j=0;j<files.length;j++){var vis=files[j].querySelectorAll('li.diag:not([hidden])').length;
var tot=files[j].querySelectorAll('li.diag').length;var c=files[j].querySelector('.shown');
if(c){c.textContent=tot?(vis+' / '+tot+' shown'):'';}}
var bars=document.querySelectorAll('.bar');
for(var k=0;k<bars.length;k++){bars[k].classList.toggle('off',!!off['r:'+bars[k].getAttribute('data-rule')]);}
var chips=document.querySelectorAll('.chip');
for(var m=0;m<chips.length;m++){var key=chips[m].getAttribute('data-key');
chips[m].setAttribute('aria-pressed',off[key]?'false':'true');}}
function toggle(key){if(off[key]){delete off[key];}else{off[key]=1;}apply();}
document.addEventListener('click',function(ev){var t=ev.target;
while(t&&t!==document){if(t.getAttribute&&t.getAttribute('data-key')){toggle(t.getAttribute('data-key'));return;}
if(t.getAttribute&&t.getAttribute('data-rule')&&t.classList.contains('bar')){toggle('r:'+t.getAttribute('data-rule'));return;}
t=t.parentNode;}});
var reset=document.getElementById('reset');
if(reset){reset.addEventListener('click',function(){off={};apply();});}
})();
"""


def _band(score: int) -> str:
    return "s-good" if score >= 90 else "s-warn" if score >= 70 else "s-bad"


def _ring(score: int, label: str) -> str:
    dash = _RING * score / 100.0
    return ('<svg class="ring" viewBox="0 0 64 64" role="img" aria-label="%s: %d of 100">'
            '<circle class="bg" cx="32" cy="32" r="26"/>'
            '<circle class="fg %s" cx="32" cy="32" r="26" stroke-dasharray="%.1f %.1f"/>'
            '<text x="32" y="33">%d</text></svg>') % (_e(label), score, _band(score), dash, _RING, score)


def _snippet(line_text: str, d: Diagnostic) -> str:
    t = line_text
    start = max(0, d.column - 1)
    end = d.end_column - 1 if d.end_line == d.line else len(t)
    start = min(start, len(t))
    end = min(max(end, start + 1), len(t)) if t else 0
    pre = post = ""
    if len(t) > _MAX_LINE:
        lo = max(0, start - 60)
        hi = min(len(t), lo + _MAX_LINE)
        pre = "\u2026" if lo > 0 else ""
        post = "\u2026" if hi < len(t) else ""
        t, start, end = t[lo:hi], start - lo, min(end, hi) - lo
    if start >= len(t):
        return _e(pre + t + post)
    return "%s%s<mark>%s</mark>%s%s" % (_e(pre), _e(t[:start]), _e(t[start:end]), _e(t[end:]), _e(post))


def _diag_html(d: Diagnostic, lines: List[str]) -> str:
    src = ""
    if 1 <= d.line <= len(lines):
        src = '<pre class="src"><span class="ln">%d</span>%s</pre>' % (d.line, _snippet(lines[d.line - 1], d))
    hint = '<div class="hint">%s</div>' % _e(d.fix_hint) if d.fix_hint else ""
    fixable = ' <span class="rid">(auto-fixable)</span>' if getattr(d, "fix", None) is not None else ""
    return ('<li class="diag" data-rule="%s" data-sev="%s"><div class="head"><span class="pos">%d:%d</span>'
            '<span class="sev %s">%s</span><span>%s</span><span class="rid">%s</span>%s</div>%s%s</li>') % (
        _e(d.rule_id), d.severity.value, d.line, d.column, d.severity.value, d.severity.value,
        _e(d.message), _e(d.rule_id), fixable, src, hint)


def _chart(counts: Counter, sev_of: Dict[str, str]) -> str:
    if not counts:
        return '<p class="muted">No findings.</p>'
    rows = counts.most_common()
    top = rows[0][1]
    h = 26
    width = 640
    left = 70
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="Findings per rule">' % (width, h * len(rows) + 6)]
    for i, (rid, n) in enumerate(rows):
        y = 4 + i * h
        w = max(3.0, (width - left - 60) * n / float(top))
        out.append('<g class="bar" data-rule="%s" tabindex="0"><title>%s: %d (click to filter)</title>'
                   '<text x="0" y="%d">%s</text><rect class="b sev-%s" x="%d" y="%d" width="%.1f" height="16" rx="3"/>'
                   '<text class="cnt" x="%.1f" y="%d">%d</text></g>' % (
                       _e(rid), _e(rid), n, y + 13, _e(rid[:10]), sev_of[rid], left, y, w, left + w + 6, y + 13, n))
    out.append("</svg>")
    return "".join(out)


def format_html(results: List[FileResult], texts: Optional[Dict[str, str]] = None, title: str = "promptlint report",
                generated: Optional[str] = None, scores=None, **_: object) -> str:
    from .. import __version__
    from ..rules import ALL_RULES, EXTRA_RULES

    texts = texts or {}
    total, per_file = scores or score_results(results)
    sev_counts = Counter(d.severity.value for r in results for d in r.diagnostics)
    rule_counts: Counter = Counter(d.rule_id for r in results for d in r.diagnostics)
    sev_of: Dict[str, str] = {}
    for r in results:
        for d in r.diagnostics:
            sev_of.setdefault(d.rule_id, d.severity.value)
    names = {r.id: r.name for r in list(ALL_RULES) + list(EXTRA_RULES.values())}
    tokens = sum(r.tokens for r in results)
    generated = generated or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    parts: List[str] = []
    parts.append('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
                 '<meta name="viewport" content="width=device-width,initial-scale=1">'
                 '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                 'style-src \'unsafe-inline\'; script-src \'unsafe-inline\'">'
                 '<title>%s</title><style>%s</style></head><body><main>' % (_e(title), _CSS))
    parts.append('<header class="top"><div><h1>%s</h1><div class="muted sub">promptlint %s &middot; %s</div></div>'
                 '<button id="theme" type="button" hidden>Toggle theme</button></header>' % (
                     _e(title), _e(__version__), _e(generated)))
    parts.append('<section class="cards" aria-label="Summary">')
    parts.append('<div class="card total">%s<div><div class="muted sub">Quality score</div>'
                 '<div class="big %s">%d/100</div></div></div>' % (_ring(total, "Total quality score"), _band(total), total))
    parts.append('<div class="card"><div class="muted sub">Files</div><div class="big">%d</div>'
                 '<div class="muted sub">~%d tokens</div></div>' % (len(results), tokens))
    parts.append('<div class="card"><div class="muted sub">Errors</div><div class="big s-bad">%d</div></div>'
                 % sev_counts["error"])
    parts.append('<div class="card"><div class="muted sub">Warnings</div><div class="big s-warn">%d</div></div>'
                 % sev_counts["warning"])
    parts.append('<div class="card"><div class="muted sub">Info</div><div class="big" style="color:var(--info)">%d</div></div>'
                 % sev_counts["info"])
    parts.append("</section>")

    parts.append("<h2>Rule distribution</h2>")
    parts.append('<div class="chart">%s</div>' % _chart(rule_counts, sev_of))

    if rule_counts:
        parts.append("<h2>Filter</h2><div class=\"filters\">")
        for sev in ("error", "warning", "info"):
            if sev_counts[sev]:
                parts.append('<button type="button" class="chip" data-key="s:%s" aria-pressed="true">%s (%d)</button>'
                             % (sev, sev, sev_counts[sev]))
        for rid, n in sorted(rule_counts.items()):
            parts.append('<button type="button" class="chip" data-key="r:%s" aria-pressed="true" title="%s">%s (%d)</button>'
                         % (_e(rid), _e(names.get(rid, "")), _e(rid), n))
        parts.append('<button type="button" id="reset">Show all</button></div>')

    parts.append("<h2>Files</h2>")
    by_path: Dict[str, FileScore] = {f.path: f for f in per_file}
    for r in sorted(results, key=lambda r: (by_path[r.path].score, r.path)):
        fs = by_path[r.path]
        text = texts.get(r.path)
        if text is None and r.diagnostics:
            try:
                text = Path(r.path).read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
            except OSError:
                text = ""
        lines = (text or "").split("\n")
        parts.append('<details class="file" %s><summary>%s<span class="fname">%s</span>'
                     '<span class="muted sub shown"></span><span class="badge %s">%d findings</span></summary>' % (
                         "open" if r.diagnostics else "", _ring(fs.score, "Score of " + r.path), _e(r.path),
                         _band(fs.score), fs.findings))
        if r.diagnostics:
            parts.append('<ul class="diags">%s</ul>' % "".join(_diag_html(d, lines) for d in r.diagnostics))
        else:
            parts.append('<div class="clean">No problems found.</div>')
        parts.append("</details>")
    if not results:
        parts.append('<p class="muted">No files were linted.</p>')
    parts.append('<footer>Generated by promptlint %s. Self-contained report: no network access, no external resources.</footer>'
                 % _e(__version__))
    parts.append("</main><script>%s</script></body></html>\n" % _JS)
    return "".join(parts)
