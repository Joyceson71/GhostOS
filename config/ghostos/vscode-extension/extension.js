'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const labels = Object.freeze({
  "luna-drift": "Luna Drift",
  "faithful-witness": "Faithful Witness",
  "lesser-light": "Lesser Light",
  "moonlit-refuge": "Moonlit Refuge",
  "night-of-praise": "Night of Praise",
  "eternal-light": "Eternal Light"
});
function desktopKey(raw) {
  try {
    const data = JSON.parse(raw);
    return Object.prototype.hasOwnProperty.call(labels, data.key)
      ? data.key : null;
  } catch (_) { return null; }
}
function desktopTheme(raw) {
  const key = desktopKey(raw);
  return key ? 'Luna OS · ' + labels[key] : null;
}
function activate(context) {
  const vscode = require('vscode');
  const dir = path.join(process.env.XDG_CONFIG_HOME || path.join(os.homedir(), '.config'), 'ghostos');
  const status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 5);
  status.text = '$(files) Luna OS';
  status.tooltip = 'Open Luna OS Developer Workspace';
  status.command = 'ghostos.welcome';
  status.show();
  context.subscriptions.push(status, vscode.commands.registerCommand('ghostos.welcome', () =>
    vscode.commands.executeCommand('workbench.action.openWalkthrough',
      'ghostos-local.ghostos-themes#ghostos-welcome', false)));
  let timer;
  let disposed = false;
  async function sync() {
    if (disposed) return;
    const preferences = vscode.workspace.getConfiguration('ghostos');
    try {
      const file = path.join(dir, 'active-appearance.json');
      if (fs.statSync(file).size > 65536) return;
      const raw = fs.readFileSync(file, 'utf8');
      const key = desktopKey(raw), name = desktopTheme(raw);
      if (!key) return;
      const config = vscode.workspace.getConfiguration('workbench');
      async function set(setting, value) {
        if (config.inspect(setting)?.globalValue !== value)
          await config.update(setting, value, vscode.ConfigurationTarget.Global);
      }
      if (preferences.get('followDesktop')) await set('colorTheme', name);
      if (preferences.get('followIcons')) {
        await set('iconTheme', 'ghostos-files-' + key);
        await set('productIconTheme', 'ghostos-symbols');
      }
      status.tooltip = 'Luna OS Developer Workspace · ' + labels[key];
    } catch (_) { /* missing desktop configuration: preserve editor theme */ }
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(sync, 200); }
  try {
    const watcher = fs.watch(dir, (_event, filename) => {
      if (!filename || filename.toString() === 'active-appearance.json') schedule();
    });
    watcher.on('error', () => watcher.close());
    context.subscriptions.push({dispose() { watcher.close(); }});
  } catch (_) { /* non-GhostOS machine: no watcher */ }
  context.subscriptions.push(vscode.workspace.onDidChangeConfiguration(event => {
    if (event.affectsConfiguration('ghostos.followDesktop') || event.affectsConfiguration('ghostos.followIcons')) schedule();
  }));
  context.subscriptions.push({dispose() { disposed = true; clearTimeout(timer); }});
  schedule();
}
module.exports = {activate, desktopTheme, desktopKey};
