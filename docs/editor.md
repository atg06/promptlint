# Editor integration

promptlint ships a zero-dependency Language Server (LSP 3.17 subset, JSON-RPC over stdio).

```
python -m promptlint.lsp      # works today
promptlint lsp                # subcommand arrives with the 1.0 CLI
```

Capabilities: full text sync, `publishDiagnostics` (source `promptlint`, code = rule id, link to
`docs/rules.md#plxxx`), `quickfix` code actions (when a diagnostic carries a `fix` with edits),
hover with the rule explanation, `shutdown`/`exit`. Workspace config is read from
`.promptlintrc.json` at the workspace root and reloaded on config changes.

## VS Code
See `editors/vscode/` (TypeScript client using `vscode-languageclient`). Settings:
`promptlint.enable`, `promptlint.path`, `promptlint.args`.

## Other editors
Neovim: `vim.lsp.start({name="promptlint", cmd={"python","-m","promptlint.lsp"}, root_dir=vim.fn.getcwd()})`.
Any LSP client works with command `python -m promptlint.lsp`.
