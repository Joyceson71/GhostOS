#!/usr/bin/env python3
"""Generate six VS Code themes from the canonical GhostOS palettes."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"config/ghostos"
TARGET=BASE/"vscode-extension"
LABELS={"haunt":"The Haunt","spectre-core":"Spectre Core","obsidian-ritual":"Obsidian Ritual","luna-drift":"Luna Drift","corpsefield":"Corpsefield","celestial-phantom":"Celestial Phantom"}
def mix(a,b,f):
    return "#"+"".join(f"{round(int(a[i:i+2],16)*(1-f)+int(b[i:i+2],16)*f):02X}" for i in (1,3,5))
def build(key,p):
    bg,surface,fg,accent=(p[k] for k in ("background","surface","foreground","accent"))
    muted=mix(bg,fg,.60);border=mix(surface,accent,.22);selected=mix(surface,accent,.20)
    green="#A3D9A5";blue="#9EC9FF";yellow="#F1D49B";red="#FF929F";cyan="#8FD8DC"
    colors={}
    def put(value,*keys):
        colors.update({k:value for k in keys})
    put(bg,"editor.background","activityBar.background","sideBar.background","statusBar.background","titleBar.activeBackground","panel.background","editorGroupHeader.tabsBackground","tab.inactiveBackground","terminal.background","minimap.background","breadcrumb.background")
    put(surface,"tab.activeBackground","input.background","dropdown.background","editorWidget.background","quickInput.background","notifications.background","menu.background","editorSuggestWidget.background","editor.lineHighlightBackground","sideBarSectionHeader.background","titleBar.inactiveBackground")
    put(fg,"foreground","editor.foreground","activityBar.foreground","sideBar.foreground","statusBar.foreground","titleBar.activeForeground","tab.activeForeground","input.foreground","dropdown.foreground","terminal.foreground","breadcrumb.foreground","menu.foreground","editorWidget.foreground","editorSuggestWidget.foreground")
    put(muted,"descriptionForeground","activityBar.inactiveForeground","tab.inactiveForeground","editorLineNumber.foreground","titleBar.inactiveForeground","input.placeholderForeground","sideBarTitle.foreground","breadcrumb.focusForeground")
    put(border,"sideBar.border","activityBar.border","panel.border","editorGroup.border","editorGroupHeader.tabsBorder","tab.border","input.border","dropdown.border","editorWidget.border","notifications.border","statusBar.border","titleBar.border","menu.border","editorIndentGuide.background1")
    put(accent,"focusBorder","activityBar.activeBorder","tab.activeBorderTop","editorCursor.foreground","editorLineNumber.activeForeground","textLink.foreground","list.highlightForeground","progressBar.background","panelTitle.activeBorder","panelTitle.activeForeground","badge.background","activityBarBadge.background","button.background","statusBarItem.remoteBackground","terminalCursor.foreground","editorIndentGuide.activeBackground1")
    put(bg,"button.foreground","badge.foreground","activityBarBadge.foreground","statusBarItem.remoteForeground")
    put(selected,"list.activeSelectionBackground","list.inactiveSelectionBackground","list.hoverBackground","quickInputList.focusBackground","menu.selectionBackground","editor.selectionBackground","editor.inactiveSelectionBackground","terminal.selectionBackground","editorSuggestWidget.selectedBackground","statusBarItem.hoverBackground")
    put(fg,"list.activeSelectionForeground","menu.selectionForeground","editorSuggestWidget.selectedForeground")
    put(mix(accent,fg,.16),"button.hoverBackground")
    put(red,"errorForeground","editorError.foreground","gitDecoration.deletedResourceForeground","terminal.ansiRed","terminal.ansiBrightRed")
    put(yellow,"editorWarning.foreground","gitDecoration.modifiedResourceForeground","terminal.ansiYellow","terminal.ansiBrightYellow")
    put(green,"gitDecoration.addedResourceForeground","gitDecoration.untrackedResourceForeground","terminal.ansiGreen","terminal.ansiBrightGreen")
    put(blue,"editorInfo.foreground","terminal.ansiBlue","terminal.ansiBrightBlue")
    put(cyan,"terminal.ansiCyan","terminal.ansiBrightCyan")
    put(accent,"terminal.ansiMagenta","terminal.ansiBrightMagenta")
    put(bg,"terminal.ansiBlack")
    put(muted,"terminal.ansiBrightBlack")
    put(fg,"terminal.ansiWhite","terminal.ansiBrightWhite")
    tokens=[]
    for name,scope,color,style in (
        ("Comments",["comment","punctuation.definition.comment"],muted,"italic"),
        ("Keywords",["keyword","storage.type","storage.modifier"],accent,""),
        ("Strings",["string","constant.other.symbol"],green,""),
        ("Numbers",["constant.numeric","constant.language"],yellow,""),
        ("Functions",["entity.name.function","support.function"],blue,""),
        ("Types",["entity.name.type","entity.name.class","support.type","support.class"],cyan,""),
        ("Variables",["variable","meta.definition.variable"],fg,""),
        ("Tags",["entity.name.tag"],accent,""),
        ("Attributes",["entity.other.attribute-name"],yellow,""),
        ("Invalid",["invalid"],red,""),
    ):
        tokens.append({"name":name,"scope":scope,"settings":{"foreground":color,"fontStyle":style}})
    return {"name":"GhostOS · "+LABELS[key],"type":"dark","semanticHighlighting":True,"colors":colors,"tokenColors":tokens}
def main():
    palettes=json.loads((BASE/"themes.json").read_text())
    assert set(palettes)==set(LABELS)
    (TARGET/"themes").mkdir(parents=True,exist_ok=True)
    package={"name":"ghostos-themes","displayName":"GhostOS Themes","publisher":"ghostos-local","version":"1.0.0","description":"Six GhostOS palettes and optional desktop synchronization","engines":{"vscode":"^1.85.0"},"categories":["Themes"],"main":"./extension.js","activationEvents":["onStartupFinished"],"extensionKind":["ui"],"capabilities":{"untrustedWorkspaces":{"supported":True}},"contributes":{"themes":[],"configuration":{"title":"GhostOS","properties":{"ghostos.followDesktop":{"type":"boolean","default":True,"description":"Follow the active GhostOS desktop theme on this machine."}}}}}
    for key,p in palettes.items():
        filename=key+"-color-theme.json"
        (TARGET/"themes"/filename).write_text(json.dumps(build(key,p),indent=2,ensure_ascii=False)+"\n")
        package["contributes"]["themes"].append({"label":"GhostOS · "+LABELS[key],"uiTheme":"vs-dark","path":"./themes/"+filename})
    (TARGET/"package.json").write_text(json.dumps(package,indent=2,ensure_ascii=False)+"\n")
if __name__=="__main__":main()
