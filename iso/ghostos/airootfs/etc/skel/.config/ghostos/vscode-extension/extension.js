'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');
const labels = Object.freeze({
  'haunt': 'The Haunt', 'spectre-core': 'Spectre Core',
  'obsidian-ritual': 'Obsidian Ritual', 'luna-drift': 'Luna Drift',
  'corpsefield': 'Corpsefield', 'celestial-phantom': 'Celestial Phantom'
});
function desktopTheme(raw) {
  try {
    const data = JSON.parse(raw);
    return Object.prototype.hasOwnProperty.call(labels, data.key)
      ? 'GhostOS · ' + labels[data.key] : null;
  } catch (_) { return null; }
}
function activate(context) {
  const vscode = require('vscode');
  const dir = path.join(process.env.XDG_CONFIG_HOME || path.join(os.homedir(), '.config'), 'ghostos');
  let timer;
  let disposed = false;
  async function sync() {
    if (disposed || !vscode.workspace.getConfiguration('ghostos').get('followDesktop')) return;
    try {
      const file = path.join(dir, 'active-appearance.json');
      if (fs.statSync(file).size > 65536) return;
      const name = desktopTheme(fs.readFileSync(file, 'utf8'));
      if (!name) return;
      const config = vscode.workspace.getConfiguration('workbench');
      if (config.inspect('colorTheme')?.globalValue !== name)
        await config.update('colorTheme', name, vscode.ConfigurationTarget.Global);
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
    if (event.affectsConfiguration('ghostos.followDesktop')) schedule();
  }));
  context.subscriptions.push({dispose() { disposed = true; clearTimeout(timer); }});
  schedule();
}
module.exports = {activate, desktopTheme};
