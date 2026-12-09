"""Phase 1 CLI: inference, explicit persistent conversations, diagnostics."""
import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
from dataclasses import replace
from .memory import Memory
from .provider import Ollama,Settings,BackendError,default_retention
from . import projects,actions,recall,coding,repo_search,quality,calculator,routing,system_info,browser,stt,conversation,desktop,workflow,intent,troubleshoot,recovery,readiness,taskplan,correction,agent,repair,tool_router,wake,consolidation,multi_agent,orchestrator,learning,performance,reminders,health_monitor,dashboard

def parser():
    p=argparse.ArgumentParser(prog="luna",description="GhostOS local development assistant")
    sub=p.add_subparsers(dest="command")
    for name in ("status","models","history","projects","serve","service-status","backend-start"):sub.add_parser(name)
    ui=sub.add_parser("ui");ui.add_argument("--wake",action="store_true",help="Open the chat page after wake-word activation")
    chat=sub.add_parser("chat")
    chat.add_argument("prompt",nargs="+")
    chat.add_argument("--model")
    chat.add_argument("--context",type=int)
    chat.add_argument("--predict",type=int)
    mode=chat.add_mutually_exclusive_group()
    mode.add_argument("--reason",action="store_true",help="Force bounded local reasoning")
    mode.add_argument("--fast",action="store_true",help="Disable reasoning for this request")
    mode.add_argument("--mode",choices=routing.MODES,help="Select auto, fast or reason")
    route=sub.add_parser("route");route.add_argument("prompt",nargs="+")
    route.add_argument("--model",default="qwen3:1.7b")
    route.add_argument("--mode",choices=routing.MODES,default="auto")
    route.add_argument("--profile",choices=("quick","balanced","detailed"),default="balanced")
    chat.add_argument("--profile",choices=("quick","balanced","detailed"),default="balanced",help="Output length budget; --predict overrides")
    chat.add_argument("--timeout",type=int)
    chat.add_argument("--keep-alive",type=int,help="Retain model for 0–60 seconds")
    chat.add_argument("--recall",action="store_true",help="Include relevant saved messages from the same scope")
    learned=chat.add_mutually_exclusive_group()
    learned.add_argument("--learned",dest="learned",action="store_true",default=None,help="Use explicitly approved lessons for this reply")
    learned.add_argument("--no-learned",dest="learned",action="store_false",help="Do not use learned context")
    chat.add_argument("--project-context",action="store_true",help="Include current Git status and saved task context from a registered project")
    chat.add_argument("--metrics",action="store_true",help="Print inference timing on stderr")
    ask=sub.add_parser("ask",help="Select a local tool or answer with Qwen")
    ask.add_argument("request",nargs="+");ask.add_argument("--project");ask.add_argument("--model")
    ask.add_argument("--preview",action="store_true",help="Show routing decision only")
    ask.add_argument("--run",action="store_true",help="Explicitly run a validated workflow; launches still require approval")
    evaluate=sub.add_parser("evaluate");evaluate.add_argument("--model");evaluate.add_argument("--reason",action="store_true")
    act=sub.add_parser("act",help="Translate a supported natural-language request into a workflow preview")
    act.add_argument("request",nargs="+");act.add_argument("--run",action="store_true")
    sub.add_parser("task-runs",help="List saved workflow runs")
    journal=sub.add_parser("task-run-status",help="Inspect a saved run and remaining steps")
    journal.add_argument("id")
    fix=sub.add_parser("task-recover",help="Analyze a saved run; optionally recheck one safe observation")
    fix.add_argument("id");fix.add_argument("--check",action="store_true")

    flow=sub.add_parser("workflow",help="Preview or explicitly run a fixed local workflow")
    flow.add_argument("name",choices=workflow.NAMES);flow.add_argument("--project")
    flow.add_argument("--app",choices=tuple(desktop.APPS));flow.add_argument("--run",action="store_true")
    wake_cmd=sub.add_parser("wake",help="Manage optional offline Luna wake word")
    wake_cmd.add_argument("operation",choices=("status","enable","disable","serve","followup-on","followup-off"),nargs="?",default="status")
    sub.add_parser("apps",help="List approved desktop applications")
    sub.add_parser("windows",help="List mapped windows without titles")
    launch=sub.add_parser("open-app");launch.add_argument("app",choices=tuple(desktop.APPS))
    focus=sub.add_parser("focus-window");focus.add_argument("address")
    sub.add_parser("doctor",help="Check local installation and dependencies")
    dev_audit=sub.add_parser("dev-audit",help="Offline Git index and npm lock metadata review")
    dev_audit.add_argument("path",nargs="?",default=".")
    consolidate=sub.add_parser("memory-consolidate",help="Review grouped explicit memories and unresolved conflicts")
    consolidate.add_argument("--project")
    note=sub.add_parser("memory-note",help="Explicitly save a keyed fact, preference or decision")
    note.add_argument("kind",choices=consolidation.KINDS);note.add_argument("key");note.add_argument("value")
    note.add_argument("--project")
    teach=sub.add_parser("learn",help="Save or revise an explicit topic correction")
    teach.add_argument("topic");teach.add_argument("value");teach.add_argument("--project")
    style=sub.add_parser("learn-style",help="Save an explicit response style")
    style.add_argument("style",choices=learning.STYLES);style.add_argument("--project")
    lessons=sub.add_parser("learn-list",help="Show current approved lessons")
    lessons.add_argument("--project")
    forget=sub.add_parser("learn-remove",help="Remove one lesson and all of its revisions from live memory")
    forget.add_argument("id");forget.add_argument("--project")
    mode_learn=sub.add_parser("learn-mode",help="Inspect or change the default use of learned context")
    mode_learn.add_argument("mode",nargs="?",choices=("on","off"))
    sub.add_parser("memory-check",help="Verify existing local memory without initializing it")
    sub.add_parser("memory-backup",help="Create a private verified SQLite snapshot")
    sub.add_parser("memory-backups",help="List available private snapshots")
    recover=sub.add_parser("memory-recover",help="Stage a recovery copy without replacing live memory")
    recover.add_argument("snapshot")
    sub.add_parser("troubleshoot",help="Read-only evidence-based system troubleshooting")
    sub.add_parser("system",help="Read-only local system snapshot")
    diagnose=sub.add_parser("diagnose");diagnose.add_argument("question",nargs="+");diagnose.add_argument("--model")
    sub.add_parser("stt-status")
    listen=sub.add_parser("listen");listen.add_argument("--seconds",type=int,default=5)
    listen.add_argument("--channel",choices=("mono","left","right"),default="mono")
    mic=sub.add_parser("mic-check",help="Measure quiet versus spoken microphone input and optionally play back locally")
    mic.add_argument("--channel",choices=("mono","left","right"),default="left")
    mic.add_argument("--seconds",type=int,default=5)
    mic.add_argument("--playback",action="store_true")

    transcribe=sub.add_parser("transcribe");transcribe.add_argument("file")
    nav=sub.add_parser("browser-open");nav.add_argument("url")
    inspect=sub.add_parser("page-read");inspect.add_argument("file")
    ask=sub.add_parser("page-ask");ask.add_argument("file");ask.add_argument("question",nargs="+");ask.add_argument("--model")
    calc=sub.add_parser("calc");calc.add_argument("expression",nargs="+")
    verify=sub.add_parser("verify-code");verify.add_argument("project");verify.add_argument("path")
    sub.add_parser("performance-status",help="Read CPU clock and resource evidence without changing power settings")
    perf=sub.add_parser("performance-benchmark",help="Fixed-answer latency and CPU clock benchmark")
    perf.add_argument("--model");perf.add_argument("--runs",type=int,choices=range(1,4),default=2)
    bench=sub.add_parser("benchmark")
    bench.add_argument("--model")
    bench.add_argument("--runs",type=int,choices=range(1,4),default=2)
    bench.add_argument("--keep-alive",type=int,default=30)
    chat.add_argument("--remember",action="store_true",help="Store this conversation locally; avoid sensitive text")
    chat.add_argument("--project",help="Attach remembered conversation to a registered project")
    chat.add_argument("--session",help="Resume a saved chat (implies --remember)")
    find=sub.add_parser("recall");find.add_argument("query",nargs="+");find.add_argument("--project")
    find.add_argument("--mode",choices=("lexical","hybrid"))
    recall_mode=sub.add_parser("recall-mode",help="Inspect or change retrieval preference for opted-in recall")
    recall_mode.add_argument("mode",nargs="?",choices=("lexical","hybrid"))

    for name in ("find-code","ask-code"):
        find_code=sub.add_parser(name)
        find_code.add_argument("project");find_code.add_argument("query",nargs="+")
        if name=="ask-code":find_code.add_argument("--model")
    candidates=sub.add_parser("code-files");candidates.add_argument("project")
    orchestration=sub.add_parser("orchestrate",help="Preview or run a coordinated local project workflow")
    orchestration.add_argument("project");orchestration.add_argument("request",nargs="+")
    orchestration.add_argument("--file",action="append",default=[]);orchestration.add_argument("--page")
    orchestration.add_argument("--run",action="store_true");orchestration.add_argument("--apply",action="store_true")
    orchestration.add_argument("--test");orchestration.add_argument("--timeout",type=int,default=30);orchestration.add_argument("--model")
    coder=sub.add_parser("code-agent",help="Discover source, propose verified patches, optionally apply a reviewed bundle")
    coder.add_argument("project");coder.add_argument("request",nargs="+")
    coder.add_argument("--file",action="append",default=[])
    coder.add_argument("--model");coder.add_argument("--discover",action="store_true")
    coder.add_argument("--apply",action="store_true");coder.add_argument("--test")
    coder.add_argument("--timeout",type=int,default=30)
    fixcode=sub.add_parser("code-repair",help="Preview or run a bounded test-driven repair")
    fixcode.add_argument("project");fixcode.add_argument("request",nargs="+")
    fixcode.add_argument("--file",required=True);fixcode.add_argument("--test",required=True)
    fixcode.add_argument("--attempts",type=int,choices=range(1,4),default=2)
    fixcode.add_argument("--timeout",type=int,default=30);fixcode.add_argument("--model")
    fixcode.add_argument("--run",action="store_true")
    bundle_undo=sub.add_parser("code-bundle-rollback",help="Preview or restore a verified multi-file bundle")
    bundle_undo.add_argument("project");bundle_undo.add_argument("id");bundle_undo.add_argument("--apply",action="store_true")
    undo=sub.add_parser("code-rollback",help="Preview or restore a completed edit from its verified backup")
    undo.add_argument("project");undo.add_argument("id");undo.add_argument("--apply",action="store_true")

    for name in ("code-review","propose"):
        code=sub.add_parser(name);code.add_argument("project");code.add_argument("path");code.add_argument("request",nargs="+")
        code.add_argument("--model")
        if name=="propose":code.add_argument("--apply",action="store_true",help="Require interactive approval after preview")
    for name in ("plan","multi-propose"):
        multi=sub.add_parser(name)
        multi.add_argument("project");multi.add_argument("request",nargs="+")
        multi.add_argument("--file",action="append",required=True,help="Select a project-relative file; repeat up to three times")
        multi.add_argument("--model")
    show=sub.add_parser("show");show.add_argument("session")
    delete=sub.add_parser("forget");delete.add_argument("session");delete.add_argument("--yes",action="store_true")
    cfg=sub.add_parser("model");cfg.add_argument("name")
    register=sub.add_parser("register");register.add_argument("name");register.add_argument("path")
    resume=sub.add_parser("continue");resume.add_argument("name",nargs="?")
    remind=sub.add_parser("remind",help="Schedule a local one-shot notification")
    remind.add_argument("title");remind.add_argument("--in-minutes",type=int,required=True);remind.add_argument("--task")
    dash=sub.add_parser("dashboard",help="Collect a read-only local command-center snapshot")
    dash.add_argument("--project")
    health=sub.add_parser("health-monitor",help="Inspect or explicitly enable/disable background health alerts")
    health.add_argument("mode",nargs="?",choices=("on","off"))
    sub.add_parser("health-snapshot",help="Read a fresh lightweight health snapshot without notifications")
    sub.add_parser("reminders",help="List local reminders and notification outcomes")
    for command in ("reminder-cancel","reminder-remove"):
        reminder=sub.add_parser(command);reminder.add_argument("id")
    task=sub.add_parser("task");task.add_argument("project");task.add_argument("title")
    listing=sub.add_parser("tasks");listing.add_argument("project")
    transition=sub.add_parser("task-state");transition.add_argument("id");transition.add_argument("state",choices=projects.STATES)
    files=sub.add_parser("files");files.add_argument("project")
    read=sub.add_parser("read");read.add_argument("project");read.add_argument("path")
    edit=sub.add_parser("edit");edit.add_argument("project");edit.add_argument("path")
    edit.add_argument("--apply",action="store_true",help="Preview then require interactive approval; replacement from stdin")
    test=sub.add_parser("test");test.add_argument("project");test.add_argument("script")
    test.add_argument("--timeout",type=int,default=30)
    test.add_argument("--run",action="store_true",help="Preview then require interactive approval")
    test.add_argument("--record-output",action="store_true",help="Opt in to storing screened stdout and stderr")
    search=sub.add_parser("search");search.add_argument("project");search.add_argument("query")
    review=sub.add_parser("review");review.add_argument("project")
    activity=sub.add_parser("activity");activity.add_argument("project")
    startup=sub.add_parser("startup");startup.add_argument("operation",choices=("status","enable","disable"))
    talk=sub.add_parser("talk",help="Explicit offline voice conversation")
    talk.add_argument("--seconds",type=int,default=5)
    talk.add_argument("--model");talk.add_argument("--project")
    talk.add_argument("--remember",action="store_true")
    talk.add_argument("--recall",action="store_true")
    talk.add_argument("--mode",choices=routing.MODES)
    talk.add_argument("--voice",choices=("auto","piper-amy","en-us+f3","en-gb+f3","en-us+f4"))
    sub.add_parser("voice-status")
    speak=sub.add_parser("speak");speak.add_argument("text",nargs="+");speak.add_argument("--voice",choices=("auto","piper-amy","en-us+f3","en-gb+f3","en-us+f4"))
    return p

def confirm_action(ident,preview):
    # A pipe, model response or --apply flag is not approval.
    try:
        with open("/dev/tty","w",encoding="utf-8") as tty,open("/dev/tty","r",encoding="utf-8") as reader:
            tty.write("\n"+preview+"\n\nType APPROVE "+ident+" to execute this exact action: ")
            tty.flush()
            return reader.readline().strip()=="APPROVE "+ident
    except OSError:raise ValueError("Interactive terminal approval required")

def main(argv=None):
    args=parser().parse_args(argv)
    if args.command in (None,"ui"):
        try:
            from .workspace import run
            return run(wake_open=getattr(args,"wake",False))
        except (OSError,ValueError,ImportError,sqlite3.Error) as exc:
            print("Luna workspace:",str(exc),file=sys.stderr);return 1
    if args.command=="mic-check":
        try:
            if not sys.stdin.isatty():raise ValueError("Microphone check requires an interactive terminal")
            stt.validate_seconds(args.seconds)
            print(json.dumps(stt.mic_check(args.channel,args.seconds,args.playback),indent=2));return 0
        except (ValueError,OSError,subprocess.SubprocessError) as exc:print("Luna:",str(exc),file=sys.stderr);return 1
        except KeyboardInterrupt:return 130
    if args.command in ("stt-status","listen","transcribe"):
        if args.command=="stt-status":
            print(json.dumps(stt.status(),indent=2));return 0
        listener=stt.Listener(getattr(args,"channel","mono"))
        try:
            if args.command=="listen":
                if not sys.stdin.isatty():raise ValueError("Microphone capture requires an interactive terminal")
                print("Recording explicitly requested microphone audio; Ctrl+C cancels.",file=sys.stderr,flush=True)
                text=listener.listen(args.seconds)
            else:text=listener.transcribe(stt.wav_pcm(args.file))
            print(text);return 0
        except KeyboardInterrupt:
            listener.cancel();return 130
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            print("Luna:",str(exc),file=sys.stderr);return 1
    if args.command in ("browser-open","page-read"):
        try:
            data=browser.open_url(args.url) if args.command=="browser-open" else browser.read_export(args.file)
            print(json.dumps(data,indent=2,ensure_ascii=False));return 0
        except (ValueError,OSError,UnicodeError,subprocess.SubprocessError) as exc:
            print("Luna:",str(exc),file=sys.stderr);return 1
    if args.command=="voice-status":
        from . import voice
        print(json.dumps(voice.status(),indent=2));return 0
    if args.command in ("apps","windows","open-app","focus-window"):
        try:
            if args.command=="apps":result=desktop.apps()
            elif args.command=="windows":result=desktop.windows()
            elif args.command=="open-app":result=desktop.launch(args.app)
            else:result=desktop.focus(args.address)
            print(json.dumps(result,indent=2,ensure_ascii=False));return 0
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            print("Luna:",str(exc),file=sys.stderr);return 1
    if args.command=="dev-audit":
        from . import dev_audit
        try:
            result=dev_audit.audit(args.path)
            print(json.dumps(result,indent=2,ensure_ascii=True))
            return 0 if result["status"]=="no_selected_findings" else 2
        except (ValueError,OSError,subprocess.SubprocessError):
            print("Luna: developer audit unavailable or incomplete; inspect repository locally",file=sys.stderr);return 1
    if args.command in ("doctor","memory-check","memory-backup","memory-backups","memory-recover"):
        try:
            if args.command=="doctor":result=readiness.collect()
            elif args.command=="memory-check":result=recovery.verify(recovery.data_root()/"memory.sqlite3")
            elif args.command=="memory-backup":result=recovery.backup()
            elif args.command=="memory-backups":result=recovery.listing()
            else:result=recovery.recover(args.snapshot)
            print(json.dumps(result,indent=2));return 0
        except (ValueError,OSError,sqlite3.Error,subprocess.SubprocessError) as exc:
            print("Luna:",str(exc),file=sys.stderr);return 1
    if args.command=="wake":
        try:
            if args.operation=="serve":return wake.serve()
            if args.operation in ("followup-on","followup-off"):
                Memory().set("wake_followup","1" if args.operation=="followup-on" else "0");print("Wake follow-up preference saved.");return 0
            print(json.dumps(wake.control(args.operation),indent=2));return 0
        except (ValueError,OSError,subprocess.SubprocessError) as exc:print("Luna:",str(exc),file=sys.stderr);return 1
    if args.command=="troubleshoot":
        try:print(json.dumps(troubleshoot.collect(),indent=2));return 0
        except (ValueError,OSError,subprocess.SubprocessError) as exc:print("Luna:",str(exc),file=sys.stderr);return 1
    if args.command=="system":
        data=system_info.collect()
        print(json.dumps({"observations":data,"threshold_findings":system_info.findings(data)},indent=2))
        return 0
    if args.command=="route":
        try:
            decision=routing.choose(" ".join(args.prompt),args.model,args.mode,args.profile)
            print(json.dumps({"mode":decision.mode,"reason":decision.reason,"model":args.model},indent=2));return 0
        except ValueError as exc:print("Luna:",str(exc),file=sys.stderr);return 1
    if args.command=="calc":
        try:print(calculator.calculate(" ".join(args.expression)));return 0
        except ValueError as exc:print("Luna:",str(exc),file=sys.stderr);return 1
    try:
        memory=Memory()
        backend=Ollama()
        cmd=args.command
        if cmd=="dashboard":
            if args.project:projects.project(memory,args.project)
            print(json.dumps(dashboard.collect(memory,backend,args.project),ensure_ascii=False,indent=2));return 0
        if cmd=="health-monitor":
            if args.mode:health_monitor.mode(memory,args.mode=="on")
            print(json.dumps(health_monitor.status(memory),indent=2));return 0
        if cmd=="health-snapshot":
            data=health_monitor.sample()
            print(json.dumps({"measurements":data,"conditions":health_monitor.assess(data),"note":"Single observation; no alerts sent."},indent=2));return 0
        if cmd in ("remind","reminders","reminder-cancel","reminder-remove"):
            if cmd=="remind":result=reminders.schedule(memory,args.title,args.in_minutes,args.task)
            elif cmd=="reminders":result=reminders.listing(memory)
            elif cmd=="reminder-cancel":result=reminders.cancel(memory,args.id)
            else:result=reminders.remove(memory,args.id)
            print(json.dumps(result,indent=2,ensure_ascii=False));return 0
        if cmd in ("serve","service-status","backend-start","startup"):
            from . import service
            if cmd=="serve":return service.serve()
            result=service.startup(args.operation) if cmd=="startup" else service.request("status" if cmd=="service-status" else "start-backend")
            print(json.dumps(result,indent=2))
            return 1 if result.get("error") else 0
        if cmd=="ask":
            prompt=" ".join(args.request)
            route=tool_router.select(memory,prompt,args.project)
            print("Luna route: "+route.kind+" ("+route.reason+")",file=sys.stderr,flush=True)
            if args.preview:
                print(json.dumps({"route":route.kind,"reason":route.reason},indent=2));return 0
            if args.run and route.kind!="workflow":raise ValueError("--run applies only to a supported workflow")
            if route.kind=="workflow":
                plan=tool_router.preview(memory,route)
                print(json.dumps({"id":plan.ident,**plan.preview()},indent=2),flush=True)
                if not args.run:return 0
                result=taskplan.execute(memory,plan,confirm=confirm_action,
                    emit=lambda row:print(json.dumps(row,ensure_ascii=False),flush=True))
                if result.get("run_id") and result["status"]!="completed":result["recovery"]=correction.review(memory,result["run_id"])
                print(json.dumps({k:v for k,v in result.items() if k!="steps"},indent=2))
                return 0 if result["status"]=="completed" else 1
            if route.kind!="chat":
                print(tool_router.format_result(route,tool_router.read(memory,route)))
                return 1 if route.kind=="blocked" else 0
            # Normal chat is still model-only, with no implicit memory or project context.
            argv=["chat",prompt,"--no-learned"]
            if args.model:argv.extend(["--model",args.model])
            return main(argv)
        if cmd=="task-recover":
            result=correction.check(memory,args.id) if args.check else correction.review(memory,args.id)
            print(json.dumps(result,indent=2,ensure_ascii=False));return 0
        if cmd in ("task-runs","task-run-status"):
            result=taskplan.listing(memory) if cmd=="task-runs" else taskplan.inspect(memory,args.id)
            print(json.dumps(result,indent=2,ensure_ascii=False));return 0
        if cmd in ("workflow","act"):
            plan=taskplan.compile_request(memory," ".join(args.request)) if cmd=="act" else taskplan.Sequence((workflow.build(memory,args.name,args.project,args.app),))
            print(json.dumps({"id":plan.ident,**plan.preview()},indent=2),flush=True)
            if not args.run:return 0
            result=taskplan.execute(memory,plan,confirm=confirm_action,
                emit=lambda row:print(json.dumps(row,indent=2,ensure_ascii=False),flush=True))
            if result.get("run_id") and result["status"]!="completed":result["recovery"]=correction.review(memory,result["run_id"])
            print(json.dumps({k:v for k,v in result.items() if k!="steps"},indent=2))
            return 0 if result["status"]=="completed" else 1
        if cmd=="talk":
            from . import service,voice
            if not sys.stdin.isatty() or not sys.stdout.isatty():raise ValueError("Voice conversation requires an interactive terminal")
            stt.validate_seconds(args.seconds)
            state=stt.status()
            if not all(state[key] for key in ("engine_present","model_present","capture_tool")):raise ValueError("Offline recognition unavailable; run luna stt-status")
            if not voice.available():raise ValueError("Offline voice playback unavailable; run luna voice-status")
            pid=projects.project(memory,args.project)["id"] if args.project else None
            models=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(models),"")
            if model not in models:raise BackendError("Select an eligible installed local model")
            session=conversation.Conversation(memory,backend,model,pid,args.remember,args.recall,
                    args.mode or memory.get("reasoning_mode","auto"),args.voice or memory.get("voice",voice.DEFAULT),int(memory.get("voice_rate",165)))
            conversation.interactive(session,args.seconds,notice=lambda text:print(text,file=sys.stderr,flush=True))
            if session.session:print("Saved session:",session.session)
            return 0
        if cmd=="page-ask":
            from . import service
            export=browser.read_export(args.file)
            prompt,length=browser.prompt_for(export," ".join(args.question))
            print(f"Luna: using {length} characters of selected offline page text; no live browser access.",file=sys.stderr)
            available=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(available),"")
            settings=Settings(model=model,context=4096,predict=384,timeout=90,temperature=.2)
            metrics={};stream=backend.stream(settings,prompt,metrics=metrics)
            visible=False
            try:
                for chunk in stream:
                    visible=visible or bool(chunk.strip())
                    print(actions.visible(chunk),end="",flush=True)
            finally:stream.close()
            print()
            if not visible:raise BackendError("Model returned no visible response")
            if metrics.get("done_reason")=="length":print("Luna: output limit reached.",file=sys.stderr)
            print("Unverified model answer based on selected excerpt; no browser actions executed.",file=sys.stderr)
            return 0
        if cmd=="diagnose":
            from . import service
            data=system_info.collect()
            print(json.dumps({"observations":data,"threshold_findings":system_info.findings(data)},indent=2),flush=True)
            prompt=system_info.prompt_for(data," ".join(args.question))
            available=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(available),"")
            settings=Settings(model=model,context=4096,predict=768,timeout=120,reasoning=model in routing.AUTO_MODELS)
            print("\nAI suggestions (not verified facts):",flush=True)
            metrics={};stream=backend.stream(settings,prompt,metrics=metrics)
            try:
                for chunk in stream:print(actions.visible(chunk),end="",flush=True)
            finally:stream.close()
            print()
            if metrics.get("done_reason")=="length":print("Luna: output limit reached.",file=sys.stderr)
            return 0
        if cmd=="evaluate":
            from . import service
            available=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(available),"")
            if model not in available:raise BackendError("Select an eligible installed model")
            print(json.dumps(quality.evaluate(backend,model,reasoning=args.reason,progress=lambda name,i,total:print(f"Evaluation {i}/{total}: {name}",file=sys.stderr,flush=True)),indent=2,ensure_ascii=False))
            return 0
        if cmd=="verify-code":
            _,root=actions.project_root(memory,args.project)
            with actions.parent_fd(root,args.path) as (fd,leaf):data,_=actions.read_at(fd,leaf)
            print(json.dumps(quality.verify(args.path,data),indent=2))
            return 0
        if cmd=="recall-mode":
            if args.mode:memory.set("recall_mode",args.mode)
            print(json.dumps({"mode":memory.get("recall_mode","lexical"),"note":"Hybrid uses local all-minilm:22m; keyword fallback on unavailable embeddings. Recall remains opt-in."},indent=2));return 0
        if cmd=="learn-mode":
            if args.mode:memory.set("learning_mode",args.mode)
            print(json.dumps({"enabled":learning.enabled(memory),"note":"Only explicit lessons; no automatic training"}));return 0
        if cmd in ("learn","learn-style","learn-list","learn-remove"):
            pid=projects.project(memory,args.project)["id"] if args.project else None
            if cmd=="learn":result=learning.teach(memory,"correction",args.topic,args.value,pid)
            elif cmd=="learn-style":result=learning.teach(memory,"style","response",args.style,pid)
            elif cmd=="learn-remove":result=learning.remove(memory,args.id,pid)
            else:result=learning.listing(memory,pid)
            print(json.dumps(result,ensure_ascii=False,indent=2));return 0
        if cmd in ("memory-consolidate","memory-note"):
            pid=projects.project(memory,args.project)["id"] if args.project else None
            result=consolidation.report(memory,pid) if cmd=="memory-consolidate" else consolidation.add(memory,args.kind,args.key,args.value,pid)
            print(json.dumps(result,ensure_ascii=False,indent=2));return 0
        if cmd=="recall":
            pid=projects.project(memory,args.project)["id"] if args.project else None
            rows=recall.search(memory," ".join(args.query),pid,mode=args.mode)
            if not rows:print("No matching saved user messages in this scope. Save a chat with --remember first.",file=sys.stderr)
            print(json.dumps(rows,indent=2,ensure_ascii=False))
            return 0
        if cmd in ("find-code","ask-code"):
            query=" ".join(args.query)
            result=repo_search.search(memory,args.project,query)
            if cmd=="find-code":
                print(json.dumps(result,indent=2,ensure_ascii=False))
                return 0
            from . import service
            prompt,selected=repo_search.prompt_for(query,result)
            print("Luna: selected source excerpts: "+", ".join(f'{item["path"]}:{item["line_start"]}-{item["line_end"]}' for item in selected),file=sys.stderr)
            available=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(available),"")
            settings=Settings(model=model,context=4096,predict=384,timeout=120,keep_alive=0,temperature=.2)
            metrics={}
            stream=backend.stream(settings,prompt,metrics=metrics)
            visible=False
            try:
                for chunk in stream:
                    visible=visible or bool(chunk.strip())
                    print(actions.visible(chunk),end="",flush=True)
            finally:stream.close()
            print()
            if not visible:raise BackendError("Model returned no visible response")
            if metrics.get("done_reason")=="length":print("Luna: answer reached output limit.",file=sys.stderr)
            print("Read-only source-based suggestions; verify citations and conclusions.",file=sys.stderr)
            return 0
        if cmd=="code-repair":
            from . import service
            plan=repair.prepare(memory,args.project," ".join(args.request),args.file,args.test,args.attempts,args.timeout)
            print(json.dumps(plan,indent=2),flush=True)
            if not args.run:return 0
            models=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(models),"")
            if model not in models:raise BackendError("Select an eligible installed model")
            result=repair.execute(memory,plan,backend,model,confirm_action,
                                  emit=lambda row:print(json.dumps(row),flush=True))
            print(json.dumps(result,indent=2))
            return 0 if result["status"] in ("baseline_passed","test_passed") else 1
        if cmd=="code-bundle-rollback":
            result=multi_agent.rollback(memory,args.project,args.id,confirm_action if args.apply else None)
            print(result.get("preview") or json.dumps(result,indent=2));return 0 if not args.apply or result.get("applied") or result.get("status")=="already_restored" else 1
        if cmd=="code-rollback":
            result=agent.rollback(memory,args.project,args.id,confirm_action if args.apply else None)
            print(result.get("preview") or json.dumps(result,indent=2))
            return 1 if args.apply and not result.get("applied") else 0
        if cmd=="orchestrate":
            from . import service
            plan=orchestrator.compile_plan(memory,args.project," ".join(args.request),args.file,args.page,args.apply,args.test,args.timeout)
            print(json.dumps(orchestrator.public_plan(plan),indent=2),flush=True)
            if not args.run:return 0
            model=None
            if args.file:
                available=dict(service.ensure_backend(backend))
                model=args.model or memory.get("model","") or next(iter(available),"")
                if model not in available:raise BackendError("Select an eligible installed model")
            result=orchestrator.execute(memory,plan,backend,model,confirm_action if args.apply else None,
                emit=lambda row:print("Stage "+row["operation"]+": "+row["status"],file=sys.stderr,flush=True))
            print(json.dumps(result,indent=2,ensure_ascii=False));return 0 if result["status"]=="completed" else 1
        if cmd=="code-agent":
            from . import service
            task=" ".join(args.request)
            if args.discover:
                if args.apply or args.test or args.file:raise ValueError("--discover is read-only and takes no file, apply or test options")
                print(json.dumps(agent.discover(memory,args.project,task),indent=2));return 0
            if args.test and not args.apply:raise ValueError("--test requires --apply and separate test approval")
            prepared=agent.prepare(memory,args.project,task,args.file)
            print("Luna selected: "+", ".join(prepared["files"]),file=sys.stderr,flush=True)
            models=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(models),"")
            if model not in models:raise BackendError("Select an eligible installed model")
            proposal=agent.propose(memory,prepared,backend,model)
            if proposal["multi_file"]:
                for row in proposal["previews"]:print(row["preview"])
                if args.apply:
                    result=agent.apply(memory,args.project,proposal,confirm_action,args.test,args.timeout)
                    print(json.dumps(result,indent=2));return 0 if result["status"] in ("patch_verified","test_passed") else 1
                print("Multi-file preview only; add --apply to review and approve the complete bundle.",file=sys.stderr)
            else:
                print(proposal["preview"],flush=True)
                print(json.dumps(proposal["static_check"]),file=sys.stderr)
                if args.apply:
                    result=agent.apply(memory,args.project,proposal,confirm_action,args.test,args.timeout)
                    print(json.dumps(result,indent=2));return 0 if result["status"] in ("patch_verified","test_passed") else 1
            return 0
        if cmd=="code-files":
            print(json.dumps(coding.candidates(memory,args.project),indent=2,ensure_ascii=False))
            return 0
        if cmd in ("plan","multi-propose"):
            from . import service
            propose=cmd=="multi-propose"
            prompt,snapshots=coding.bundle(memory,args.project,args.file," ".join(args.request),propose)
            available=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(available),"")
            settings=Settings(model=model,context=4096,predict=1024 if propose else 384,timeout=120,keep_alive=0,temperature=.2)
            print("Luna: selected files: "+", ".join(snapshots)+"; read-only "+cmd,file=sys.stderr)
            metrics={}
            stream=backend.stream(settings,prompt,metrics=metrics,json_schema=coding.proposal_schema(snapshots) if propose else None)
            try:
                chunks=[]
                for chunk in stream:
                    chunks.append(chunk)
                    if not propose:print(actions.visible(chunk),end="",flush=True)
                answer="".join(chunks)
            finally:stream.close()
            if not answer.strip():raise BackendError("Model returned no visible response")
            if not propose:
                print()
                if metrics.get("done_reason")=="length":print("Luna: plan reached the output limit.",file=sys.stderr)
                print("Read-only model suggestions; no tasks, edits or tests executed.",file=sys.stderr)
            else:
                if metrics.get("done_reason")=="length":raise BackendError("Proposal reached output limit; no files changed")
                for row in coding.multi_preview(memory,args.project,snapshots,answer):
                    print(row["preview"])
                print("Preview only. Python/JSON replacements checked without execution; other formats unchecked. Review and apply individual edits separately.",file=sys.stderr)
            return 0
        if cmd in ("code-review","propose"):
            from . import service
            original,expected=coding.source(memory,args.project,args.path)
            prompt=coding.prompt_for(args.path,original," ".join(args.request),cmd=="propose")
            available=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(available),"")
            settings=Settings(model=model,context=4096,predict=1024,timeout=120,keep_alive=0,temperature=.2)
            print("Luna: reviewing selected file locally…" if cmd=="code-review" else "Luna: generating proposed replacement locally…",file=sys.stderr)
            metrics={}
            stream=backend.stream(settings,prompt,json_output=cmd=="propose",metrics=metrics)
            try:
                chunks=[]
                for chunk in stream:
                    chunks.append(chunk)
                    if cmd=="code-review":print(actions.visible(chunk),end="",flush=True)
                answer="".join(chunks)
                if not answer.strip():raise BackendError("Model returned no visible response")
            finally:stream.close()
            if cmd=="code-review":
                print()
                if metrics.get("done_reason")=="length":print("Luna: review reached the output limit.",file=sys.stderr)
            else:
                if metrics.get("done_reason")=="length":raise BackendError("Proposal reached the output limit; no edit was made")
                new=coding.replacement(answer)
                check=quality.verify(args.path,new)
                print("Luna: static check: "+check["check"]+" — "+check["status"]+"; no code executed",file=sys.stderr)
                result=actions.edit(memory,args.project,args.path,new,confirm_action if args.apply else None,expected_sha256=expected)
                print(result["preview"] if "preview" in result else json.dumps(result,indent=2))
                if args.apply and not result["applied"]:return 1
            return 0
        if cmd=="performance-status":
            print(json.dumps(performance.report(),indent=2));return 0
        if cmd=="performance-benchmark":
            from . import service
            models=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(models),"")
            if model not in models:raise BackendError("Select an eligible installed model")
            result=performance.benchmark(backend,Settings(model=model,predict=32,timeout=90,temperature=0,keep_alive=30),args.runs)
            print(json.dumps(result,indent=2));return 0
        if cmd=="benchmark":
            from . import service
            models=dict(service.ensure_backend(backend))
            model=args.model or memory.get("model","") or next(iter(models),"")
            settings=Settings(model=model,predict=32,timeout=60,keep_alive=args.keep_alive)
            rows=[]
            for index in range(args.runs):
                metrics={}
                answer="".join(backend.stream(settings,"Reply with a short greeting in one sentence.",metrics=metrics))
                if not answer.strip():raise BackendError("Empty benchmark response")
                rows.append({"run":index+1,**metrics})
            print(json.dumps({"runs":rows,"keep_alive_seconds":settings.keep_alive,
                              "note":"Inference timings exclude backend startup; no chat contents saved. First run is not necessarily cold."},indent=2))
            return 0
        if cmd=="speak":
            from .voice import Speech,DEFAULT
            speech=Speech()
            try:speech.speak(" ".join(args.text),args.voice or memory.get("voice",DEFAULT),int(memory.get("voice_rate",165)))
            except KeyboardInterrupt:speech.cancel();raise
            return 0
        if cmd=="files":
            print(json.dumps(actions.list_files(memory,args.project),indent=2))
        elif cmd=="search":
            print(json.dumps(actions.search(memory,args.project,args.query),indent=2,ensure_ascii=False))
        elif cmd=="review":
            print(json.dumps(actions.review(memory,args.project),indent=2))
        elif cmd=="read":
            print(actions.read(memory,args.project,args.path))
        elif cmd=="edit":
            if sys.stdin.isatty():raise ValueError("Pipe replacement text into stdin; preview is the default")
            data=sys.stdin.buffer.read(actions.MAX_FILE+1)
            result=actions.edit(memory,args.project,args.path,data,confirm_action if args.apply else None)
            if "preview" in result:print(result["preview"])
            else:print(json.dumps(result,indent=2))
            if args.apply and not result["applied"]:return 1
        elif cmd=="test":
            result=actions.test(memory,args.project,args.script,args.timeout,confirm_action if args.run else None,args.record_output)
            print(json.dumps(result,indent=2,ensure_ascii=False))
            if args.run and result["state"]!="completed":return 1
        elif cmd=="activity":
            print(json.dumps(actions.activity(memory,args.project),indent=2,ensure_ascii=False))
        elif cmd=="register":
            print(json.dumps(projects.register(memory,args.name,args.path),indent=2))
        elif cmd=="projects":
            print(json.dumps(projects.projects(memory),indent=2))
        elif cmd=="continue":
            print(json.dumps(projects.continuation(memory,args.name),indent=2))
        elif cmd=="task":
            print("Task:",projects.add_task(memory,args.project,args.title))
        elif cmd=="tasks":
            print(json.dumps(projects.tasks(memory,args.project),indent=2))
        elif cmd=="task-state":
            projects.change_task(memory,args.id,args.state);print("Task state recorded:",args.state)
        elif cmd=="status":
            print("Luna memory:",memory.path)
            print("Ollama executable:", "installed" if shutil.which("ollama") else "not found")
            print("Preferred model:",memory.get("model","automatic (smallest eligible Qwen first)"))
            try:models=backend.models()
            except BackendError as exc:print("Backend unavailable:",exc);return 1
            print("Backend ready; eligible local models:",len(models))
            return 0 if models else 1
        if cmd=="models":
            models=backend.models()
            for name,size in models:print(f"{name}  {size/1024**3:.2f} GiB on disk")
            if not models:print("No eligible local models. Install one explicitly with Ollama.");return 1
        elif cmd=="model":
            if args.name not in dict(backend.models()):raise ValueError("Model is not an eligible local installation")
            memory.set("model",args.name);print("Preferred model:",args.name)
        elif cmd=="history":
            print(json.dumps(memory.sessions(),indent=2))
        elif cmd=="show":
            print(json.dumps(memory.history(args.session,100),ensure_ascii=False,indent=2))
        elif cmd=="forget":
            if not args.yes:raise ValueError("Pass --yes to delete this specific saved conversation")
            memory.delete(args.session);print("Conversation deleted from Luna database")
        elif cmd=="chat":
            project_id=projects.project(memory,args.project)["id"] if args.project else None
            if args.session and memory.session(args.session)["model"] in ("memory-note",learning.MODEL):raise ValueError("Memory notes cannot be resumed as chats")
            if args.session and project_id is not None and memory.session(args.session)["project_id"]!=project_id:
                raise ValueError("Saved conversation belongs to another project")
            if args.session:project_id=memory.session(args.session)["project_id"]
            if args.project and not (args.remember or args.session or args.recall or args.project_context or (args.learned if args.learned is not None else learning.enabled(memory))):raise ValueError("--project requires explicit context, learning or saved conversation")
            model=args.model or memory.get("model","")
            if args.session and not args.model:model=memory.session(args.session)["model"]
            from . import service
            available=dict(service.ensure_backend(backend))
            model=model or next(iter(available),"")
            if model not in available:raise BackendError("Select an eligible installed model with luna models")
            prompt=" ".join(args.prompt)
            selected_mode="reason" if args.reason else "fast" if args.fast else args.mode or memory.get("reasoning_mode","auto")
            decision=routing.choose(prompt,model,selected_mode,args.profile)
            thinking=decision.mode=="reason"
            settings=Settings(model=model,context=args.context if args.context is not None else int(memory.get("context",2048)),
                predict=args.predict if args.predict is not None else (768 if thinking else {"quick":96,"balanced":int(memory.get("predict",256)),"detailed":768}[args.profile]),timeout=args.timeout if args.timeout is not None else int(memory.get("timeout",120)),
                keep_alive=args.keep_alive if args.keep_alive is not None else int(memory.get("keep_alive",default_retention())),reasoning=thinking)
            history=memory.history(args.session) if args.session else []
            answer=[]
            metrics={}
            excerpts=recall.search(memory,prompt,project_id,args.session) if args.recall else []
            if args.recall:print(f"Recall: {len(excerpts)} relevant saved messages",file=sys.stderr)
            if thinking:print("Luna: reasoning locally ("+decision.reason+"); final answer will stream when ready.",file=sys.stderr,flush=True)
            options={}
            if args.project_context:
                if project_id is None:raise ValueError("--project-context requires a registered project or project session")
                with memory.connect() as db:
                    record=db.execute("SELECT name FROM projects WHERE id=?",(project_id,)).fetchone()
                if not record:raise ValueError("Project no longer registered")
                options["project_context"]=projects.chat_context(memory,record["name"])
                print("Context: current Git status and saved tasks from "+record["name"],file=sys.stderr)
            learned_context=learning.context(memory,prompt,project_id,args.learned)
            if learned_context:
                options["learning_context"]=learned_context
                print("Using explicitly approved learning context.",file=sys.stderr)
            stream=backend.stream(settings,prompt,history,metrics=metrics,recalled=recall.context(excerpts),**options)
            try:
                for chunk in stream:
                    # Prevent terminal escape injection from model output.
                    chunk="".join(c for c in chunk if c in "\n\t" or c.isprintable())
                    print(chunk,end="",flush=True);answer.append(chunk)
                print()
                if not "".join(answer).strip():raise BackendError("Model returned no visible response")
                if (args.remember or args.session) and metrics.get("done_reason")!="length":
                    ident=args.session or memory.new_session(model,project_id)
                    if memory.save_turn(ident,prompt,"".join(answer)):print("Saved session:",ident,file=sys.stderr)
                    else:print("Conversation not saved: possible secret detected",file=sys.stderr)
                memory.audit("chat","completed")
                if metrics.get("done_reason")=="length":print("Luna: output limit reached; use --profile detailed or --predict.",file=sys.stderr)
                if args.metrics:print(json.dumps({**metrics,"routing":decision.mode,"routing_reason":decision.reason}),file=sys.stderr)
            except KeyboardInterrupt:
                memory.audit("chat","cancelled");print("\nCancelled; partial response not saved",file=sys.stderr);return 130
            except BackendError:
                memory.audit("chat","failed");raise
            finally:stream.close()
        return 0
    except KeyboardInterrupt:
        print("Luna: cancelled; check activity for any unconfirmed outcome",file=sys.stderr);return 130
    except (ValueError,OSError,sqlite3.Error,BackendError) as exc:
        print("Luna:",str(exc),file=sys.stderr);return 1
