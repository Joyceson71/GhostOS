"""Phase 1 CLI: inference, explicit persistent conversations, diagnostics."""
import argparse
import json
import shutil
import sqlite3
import sys
from dataclasses import replace
from .memory import Memory
from .provider import Ollama,Settings,BackendError

def parser():
    p=argparse.ArgumentParser(prog="luna",description="GhostOS local development assistant")
    sub=p.add_subparsers(dest="command")
    for name in ("status","models","history","ui"):sub.add_parser(name)
    chat=sub.add_parser("chat")
    chat.add_argument("prompt",nargs="+")
    chat.add_argument("--model")
    chat.add_argument("--context",type=int)
    chat.add_argument("--predict",type=int)
    chat.add_argument("--timeout",type=int)
    chat.add_argument("--remember",action="store_true",help="Store this conversation locally; avoid sensitive text")
    chat.add_argument("--session",help="Resume a saved chat (implies --remember)")
    show=sub.add_parser("show");show.add_argument("session")
    delete=sub.add_parser("forget");delete.add_argument("session");delete.add_argument("--yes",action="store_true")
    cfg=sub.add_parser("model");cfg.add_argument("name")
    return p

def main(argv=None):
    args=parser().parse_args(argv)
    if args.command in (None,"ui"):
        import subprocess
        try:return subprocess.call(["ghost-command","--luna"])
        except OSError:print("Luna desktop launcher missing",file=sys.stderr);return 1
    try:
        memory=Memory()
        backend=Ollama()
        cmd=args.command
        if cmd=="status":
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
            model=args.model or memory.get("model","")
            if args.session and not args.model:model=memory.session(args.session)["model"]
            available=dict(backend.models())
            model=model or next(iter(available),"")
            if model not in available:raise BackendError("Select an eligible installed model with luna models")
            settings=Settings(model=model,context=args.context if args.context is not None else 2048,
                predict=args.predict if args.predict is not None else 256,timeout=args.timeout if args.timeout is not None else 120)
            prompt=" ".join(args.prompt)
            history=memory.history(args.session) if args.session else []
            answer=[]
            stream=backend.stream(settings,prompt,history)
            try:
                for chunk in stream:
                    # Prevent terminal escape injection from model output.
                    chunk="".join(c for c in chunk if c in "\n\t" or c.isprintable())
                    print(chunk,end="",flush=True);answer.append(chunk)
                print()
                if not "".join(answer).strip():raise BackendError("Model returned no visible response")
                if args.remember or args.session:
                    ident=args.session or memory.new_session(model)
                    if memory.save_turn(ident,prompt,"".join(answer)):print("Saved session:",ident,file=sys.stderr)
                    else:print("Conversation not saved: possible secret detected",file=sys.stderr)
                memory.audit("chat","completed")
            except KeyboardInterrupt:
                memory.audit("chat","cancelled");print("\nCancelled; partial response not saved",file=sys.stderr);return 130
            except BackendError:
                memory.audit("chat","failed");raise
            finally:stream.close()
        return 0
    except (ValueError,OSError,sqlite3.Error,BackendError) as exc:
        print("Luna:",str(exc),file=sys.stderr);return 1
