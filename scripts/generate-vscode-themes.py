#!/usr/bin/env python3
"""Generate six VS Code themes from the canonical Luna OS palettes."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"config/ghostos"
TARGET=BASE/"vscode-extension"
LABELS={'luna-drift': 'Luna Drift', 'faithful-witness': 'Faithful Witness', 'lesser-light': 'Lesser Light', 'moonlit-refuge': 'Moonlit Refuge', 'night-of-praise': 'Night of Praise', 'eternal-light': 'Eternal Light'}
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
    # Complete workbench surfaces: editor chrome, dialogs, diff, debugging, settings and terminal.
    put(bg,"welcomePage.background","editorPane.background","editorGroup.emptyBackground","sideBarStickyScroll.background","editorStickyScroll.background","terminalStickyScroll.background","quickInputTitle.background","banner.background","commandCenter.background","editorOverviewRuler.border","statusBar.noFolderBackground")
    put(surface,"welcomePage.tileBackground","welcomePage.progress.background","settings.headerForeground","editorHoverWidget.background","peekViewEditor.background","peekViewResult.background","peekViewTitle.background","breadcrumbPicker.background","debugToolBar.background","notificationCenterHeader.background","notifications.background","sideBarSectionHeader.background","commandCenter.activeBackground","editorGroupHeader.noTabsBackground","editorGutter.background","terminal.tab.activeBorder")
    put(fg,"commandCenter.foreground","commandCenter.activeForeground","settings.headerForeground","peekViewTitleLabel.foreground","notificationCenterHeader.foreground","editorHoverWidget.foreground","editorGhostText.foreground","editorLightBulb.foreground","banner.foreground","statusBar.noFolderForeground")
    put(muted,"commandCenter.inactiveForeground","peekViewTitleDescription.foreground","editorCodeLens.foreground","editorInlayHint.foreground","editorWhitespace.foreground","editorBracketMatch.border","list.deemphasizedForeground","settings.descriptionForeground")
    put(border,"commandCenter.border","commandCenter.activeBorder","welcomePage.tileBorder","editorHoverWidget.border","editorStickyScroll.border","peekView.border","settings.dropdownBorder","settings.textInputBorder","settings.numberInputBorder","editorGroupHeader.border","terminal.border","notificationCenter.border","notificationToast.border","scrollbar.shadow")
    put(accent,"welcomePage.progress.foreground","settings.modifiedItemIndicator","editor.findMatchBorder","editor.findMatchHighlightBorder","textLink.activeForeground","inputOption.activeBorder","inputOption.activeForeground","activityBar.activeFocusBorder","panelTitle.activeBorder","tab.activeModifiedBorder","debugIcon.startForeground","debugIcon.continueForeground")
    put(selected,"welcomePage.tileHoverBackground","commandCenter.activeBackground","inputOption.activeBackground","editor.hoverHighlightBackground","editor.wordHighlightBackground","editor.wordHighlightStrongBackground","peekViewResult.selectionBackground","editor.findMatchHighlightBackground","settings.focusedRowBackground","editorInlayHint.background","editorStickyScrollHover.background","terminal.hoverHighlightBackground")
    put(mix(surface,green,.18),"diffEditor.insertedTextBackground","diffEditor.insertedLineBackground")
    put(mix(surface,red,.18),"diffEditor.removedTextBackground","diffEditor.removedLineBackground")
    put(green,"editorGutter.addedBackground","minimapGutter.addedBackground","debugIcon.breakpointUnverifiedForeground")
    put(red,"editorGutter.deletedBackground","minimapGutter.deletedBackground","debugIcon.breakpointForeground","debugIcon.stopForeground")
    put(yellow,"editorGutter.modifiedBackground","minimapGutter.modifiedBackground","editor.findMatchForeground")
    put(mix(surface,accent,.5),"scrollbarSlider.background")
    put(mix(surface,accent,.7),"scrollbarSlider.hoverBackground","scrollbarSlider.activeBackground")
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
    return {"name":"Luna OS · "+LABELS[key],"type":"dark","semanticHighlighting":True,"colors":colors,"tokenColors":tokens}
def main():
    palettes=json.loads((BASE/"themes.json").read_text())
    assert set(palettes)==set(LABELS)
    (TARGET/"themes").mkdir(parents=True,exist_ok=True)
    package={"name":"ghostos-themes","displayName":"Luna OS Themes","publisher":"ghostos-local","version":"1.3.0","description":"Luna OS complete editor appearance, icons and desktop synchronization","engines":{"vscode":"^1.85.0"},"categories":["Themes"],"main":"./extension.js","activationEvents":["onStartupFinished"],"extensionKind":["ui"],"capabilities":{"untrustedWorkspaces":{"supported":True}},"contributes":{"themes":[],"configuration":{"title":"Luna OS","properties":{"ghostos.followDesktop":{"type":"boolean","default":True,"description":"Follow the active Luna OS desktop theme on this machine."}}}}}
    for key,p in palettes.items():
        filename=key+"-color-theme.json"
        (TARGET/"themes"/filename).write_text(json.dumps(build(key,p),indent=2,ensure_ascii=False)+"\n")
        package["contributes"]["themes"].append({"label":"Luna OS · "+LABELS[key],"uiTheme":"vs-dark","path":"./themes/"+filename})
    package["icon"]="media/ghostos.png"
    package["contributes"]["iconThemes"]=[{"id":"ghostos-files-"+key,"label":"Luna OS Files · "+label,"path":"./icons/"+key+"-file-icon-theme.json"} for key,label in LABELS.items()]
    package["contributes"]["productIconThemes"]=[{"id":"ghostos-symbols","label":"Luna OS Symbols","path":"./producticons/ghostos-product-icon-theme.json"}]
    package["contributes"]["configuration"]["properties"]["ghostos.followIcons"]={"type":"boolean","default":True,"description":"Follow the desktop file-icon palette and use Luna OS product icons."}
    package["contributes"]["commands"]=[{"command":"ghostos.welcome","title":"Luna OS: Open Welcome"}]
    package["contributes"]["walkthroughs"]=[{"id":"ghostos-welcome","title":"Luna OS Developer Workspace","description":"Your desktop identity, carried into your editor.","steps":[{"id":"appearance","title":"Moonlit appearance","description":"Use Luna OS themes, file icons and product icons. [Choose a color theme](command:workbench.action.selectTheme).","media":{"image":"media/welcome.svg","altText":"Luna OS developer workspace emblem"}},{"id":"terminal","title":"Developer terminal","description":"Open the integrated terminal with your Luna OS shell prompt. [Open Terminal](command:workbench.action.terminal.toggleTerminal).","media":{"image":"media/welcome.svg","altText":"Luna OS terminal identity"}}]}]
    (TARGET/"package.json").write_text(json.dumps(package,indent=2,ensure_ascii=False)+"\n")
if __name__=="__main__":main()
