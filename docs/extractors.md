# Prompt extractors

Plain text prompt files are linted as they are. Source files and structured documents are reduced to their prompt strings first, so that promptlint lints the prompt and not the surrounding code. Every finding is mapped back to the original file's line and column.

Extraction runs automatically for the file types below. Files that cannot be parsed fall back to plain-text linting. A Python file with no prompt-like strings yields no findings.

## Which files are scanned

| Extension | Scanned in a directory | Extractor |
| --- | --- | --- |
| `.txt`, `.prompt`, `.j2`, `.jinja`, `.jinja2` | yes | none (plain text) |
| `.md` without frontmatter | yes | none (plain text) |
| `.md` with YAML frontmatter | yes | Markdown |
| `.yaml`, `.yml`, `.json` | yes | YAML, JSON |
| `.py`, `.pyi` | only if named, or matched by `include` | Python |
| `.ipynb` | only if named, or matched by `include` | Jupyter |
| `.js`, `.jsx`, `.ts`, `.tsx`, `.mjs`, `.cjs` | only if named, or matched by `include` | JavaScript and TypeScript |

To scan source files during a directory run, set `include` to the patterns you want. Each file must match it:

```json
{ "include": ["**/*.py", "**/*.ipynb", "prompts/**/*.txt"] }
```

## Python

The Python extractor uses the standard `ast` module. It takes string literals and f-strings from:

- assignments to names that contain `prompt`, `instruction`, or `system`, such as `SYSTEM_PROMPT = "..."`, `cfg["system_prompt"] = "..."`, and `Agent(instructions="...")`;
- arguments and defaults of parameters with those names;
- `"content"` values of chat messages, written as `{"role": ..., "content": ...}` or `dict(role=..., content=...)`. Messages with the roles `assistant`, `tool`, `function`, or `model` are skipped.

Concatenation, `.format()`, `.strip()`, and `textwrap.dedent()` are looked through. In an f-string, each replacement field becomes a placeholder, so PL004 can flag a `{user_name}` field that is not wrapped in delimiters.

Strings with fewer than three words are ignored. That skips file names, keys, and identifiers.

## YAML and JSON

Keys are matched by name, and a string is treated as a prompt when its key:

- contains `prompt`, `instruction`, or `system`, or equals `template` or `prompt_template`;
- is `content` and sits under a chat `role`, or inside a `messages`, `conversation`, `history`, `chat`, or `prompts` section;
- is `text` inside an OpenAI-style content part (`{"type": "text", "text": "..."}`).

A JSON chat file in the OpenAI format works without any change:

```json
{
  "messages": [
    { "role": "system", "content": "You are a support assistant. Answer in two sentences." },
    { "role": "user", "content": "{{ question }}" },
    { "role": "assistant", "content": "Example reply that is not linted." }
  ]
}
```

YAML is parsed with a small built-in parser that handles mappings, sequences, scalars, and block scalars. With the optional `yaml` extra (`pip install "promptlint[yaml]"`), PyYAML is used instead.

## Markdown with frontmatter

A Markdown file that starts with a YAML frontmatter block is linted in two parts: the prompt-like frontmatter keys (the same rules as YAML) and the body. A file without frontmatter is plain text.

```markdown
---
name: summarizer
system: You are a precise summarizer.
---
Summarize the report in a few sentences.
```

## Jupyter notebooks

Markdown cells are linted as text. Code cells go through the Python extractor, after IPython magics (`%` and `!` lines) are commented out.

## JavaScript and TypeScript

The JavaScript and TypeScript extractor is regular-expression based. It finds template literals, strings, and `dedent(...)` or tagged templates assigned to prompt-like names, and chat objects with a `role` and a `content` value. Template placeholders such as `${userName}` are kept as placeholders. Complex expressions are reduced to their first identifier.

No JavaScript parser is involved, so unusual syntax can be missed. The extractor never raises an error.

## Source maps and fixes

Each extracted segment remembers where its characters came from. A finding in an extracted prompt is reported at the position in the original file. Messages that refer to a line inside the prompt are rewritten to the file's line number.

Autofixes need the original characters. In an extracted file, a fix is applied only when its edits map to a contiguous, unescaped copy of the original text. Replacement text must consist of safe characters: letters, digits, spaces, and `.,;!?()-/`. Any other fix is skipped and reported on stderr. Plain text files are not affected by these limits.

## Limits

- Only the names and keys listed above are recognised. Rename a prompt variable so that its name contains `prompt`, `instruction`, or `system`, or move the text into a plain-text file that you lint by name.
- The JavaScript and TypeScript extractor is regular-expression based, so unusual syntax can be missed.
