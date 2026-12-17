# promptlint for VS Code

Live diagnostics, rule hovers and quick fixes for LLM prompts, powered by the
[promptlint](https://github.com/atg06/promptlint) language server (zero dependencies, offline).

## Requirements
Install promptlint (`pip install promptlint`). The extension runs `promptlint lsp`
and falls back to `python -m promptlint.lsp` when the executable is not on PATH.

## Settings
| Setting | Default | Meaning |
|---|---|---|
| `promptlint.enable` | `true` | Turn the server on or off |
| `promptlint.path` | `""` | Path to the promptlint executable |
| `promptlint.args` | `["lsp"]` | Arguments for the executable |

Workspace rules come from `.promptlintrc.json` at the workspace root. Languages: `prompt`
(`.prompt`), plaintext, markdown, jinja, yaml. Command: `promptlint: Restart Language Server`.

## Build
```
npm install
npm run compile
npm run package
```
