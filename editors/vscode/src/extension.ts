import * as vscode from "vscode";
import {
  LanguageClient,
  LanguageClientOptions,
  ServerOptions,
  TransportKind,
} from "vscode-languageclient/node";
import { spawnSync } from "child_process";

let client: LanguageClient | undefined;

const SELECTOR = ["prompt", "plaintext", "markdown", "jinja", "yaml"].map((language) => ({
  scheme: "file",
  language,
}));

function exists(cmd: string): boolean {
  const probe = spawnSync(cmd, ["--version"], { stdio: "ignore", shell: false });
  return !probe.error && probe.status === 0;
}

function serverOptions(): ServerOptions {
  const cfg = vscode.workspace.getConfiguration("promptlint");
  const configured = (cfg.get<string>("path") ?? "").trim();
  const args = cfg.get<string[]>("args") ?? ["lsp"];
  let command: string;
  let finalArgs: string[];
  if (configured) {
    command = configured;
    finalArgs = args;
  } else if (exists("promptlint")) {
    command = "promptlint";
    finalArgs = args;
  } else {
    // Fallback: the module entry point needs no console script on PATH.
    command = process.platform === "win32" ? "python" : "python3";
    finalArgs = ["-m", "promptlint.lsp"];
  }
  return { command, args: finalArgs, transport: TransportKind.stdio };
}

async function start(): Promise<void> {
  if (!vscode.workspace.getConfiguration("promptlint").get<boolean>("enable", true)) {
    return;
  }
  const options: LanguageClientOptions = {
    documentSelector: SELECTOR,
    synchronize: {
      fileEvents: vscode.workspace.createFileSystemWatcher("**/.promptlintrc.json"),
    },
    outputChannelName: "promptlint",
  };
  client = new LanguageClient("promptlint", "promptlint", serverOptions(), options);
  await client.start();
}

async function stop(): Promise<void> {
  if (client) {
    await client.stop();
    client = undefined;
  }
}

export async function activate(context: vscode.ExtensionContext): Promise<void> {
  context.subscriptions.push(
    vscode.commands.registerCommand("promptlint.restart", async () => {
      await stop();
      await start();
    }),
    vscode.workspace.onDidChangeConfiguration(async (e) => {
      if (e.affectsConfiguration("promptlint")) {
        await stop();
        await start();
      }
    })
  );
  await start();
}

export async function deactivate(): Promise<void> {
  await stop();
}
