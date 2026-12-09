"""Explicit turn-taking for offline voice chat. Never dispatches model actions."""
import subprocess
from . import actions, recall, routing, stt, voice, learning
from .memory import safe_text
from .provider import Settings, BackendError, default_retention

class Conversation:
    def __init__(self,memory,backend,model,project=None,remember=False,use_recall=False,mode="auto",voice_name="auto",rate=165,use_learning=None):
        self.memory=memory;self.backend=backend;self.model=model
        self.project=project;self.remember=remember;self.use_recall=use_recall
        self.mode=mode;self.voice_name=voice_name;self.rate=rate;self.use_learning=use_learning
        self.history=[];self.session=None
    def reply(self,prompt,emit=lambda text:None,notice=lambda text:None,cancel=None):
        if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>4000:
            raise ValueError("Enter 1–4000 characters")
        if not safe_text(prompt):raise ValueError("Potential sensitive content; remove it before voice chat")
        if cancel:cancel.check()
        decision=routing.choose(prompt,self.model,self.mode)
        thinking=decision.mode=="reason"
        settings=Settings(model=self.model,context=2048,predict=768 if thinking else 192,
                          timeout=120,keep_alive=default_retention(),reasoning=thinking)
        excerpts=recall.search(self.memory,prompt,self.project,self.session) if self.use_recall else []
        notice("Inference: "+decision.mode+" ("+decision.reason+")")
        metrics={};chunks=[]
        learned=learning.context(self.memory,prompt,self.project,self.use_learning)
        options={"learning_context":learned} if learned else {}
        if learned:notice("Using explicitly approved learning context.")
        if cancel:options["cancel"]=cancel;cancel.check()
        stream=self.backend.stream(settings,prompt,self.history,metrics=metrics,recalled=recall.context(excerpts),**options)
        try:
            for chunk in stream:
                clean=actions.visible(chunk)
                emit(clean);chunks.append(clean)
        finally:stream.close()
        if cancel:cancel.check()
        answer="".join(chunks)
        if not answer.strip():raise BackendError("Model returned no visible response")
        complete=metrics.get("done_reason")!="length"
        if complete and safe_text(answer):
            self.history=(self.history+[{"role":"user","content":prompt},{"role":"assistant","content":answer}])[-4:]
            if self.remember:
                ident=self.session or self.memory.new_session(self.model,self.project)
                if self.memory.save_turn(ident,prompt,answer):self.session=ident
        return {"answer":answer,"complete":complete,"speakable":complete and safe_text(answer),"metrics":metrics,"session":self.session}

def reviewed_prompt(transcript,read=input,emit=print):
    """An empty response is never consent to send."""
    emit("Transcript: "+transcript)
    choice=read("[s]end / [e]dit / [r]etry / [q]uit: ").strip().lower()
    if choice=="s":return "send",transcript
    if choice=="e":
        text=read("Edited prompt (empty cancels): ").strip()
        return ("send",text) if text else ("retry",None)
    if choice=="q":return "quit",None
    return "retry",None

def interactive(session,seconds=5,read=input,emit=print,notice=print):
    stt.validate_seconds(seconds)
    notice("Voice chat: Enter records one turn; q exits. Audio is not saved. Replies are spoken aloud.")
    while True:
        try:choice=read("Enter to record / q to quit: ").strip().lower()
        except EOFError:return
        if choice=="q":return
        if choice:continue
        listener=stt.Listener()
        notice("Recording "+str(seconds)+" seconds… Ctrl+C cancels.")
        try:
            transcript=listener.listen(seconds)
        except KeyboardInterrupt:
            listener.cancel();return
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            notice("Recognition failed: "+str(exc));continue
        try:decision,prompt=reviewed_prompt(transcript,read,emit)
        except EOFError:return
        if decision=="quit":return
        if decision!="send":continue
        emit("Luna:")
        try:
            result=session.reply(prompt,lambda text:print(text,end="",flush=True),notice)
        except KeyboardInterrupt:
            notice("Conversation cancelled; incomplete reply not spoken.");return
        except (BackendError,ValueError,OSError) as exc:
            notice("Reply failed: "+str(exc)+". Start another turn or quit; no automatic retry.")
            continue
        print()
        if not result["complete"]:
            notice("Output limit reached; incomplete reply not saved or spoken.");continue
        if not result["speakable"]:
            notice("Potential sensitive reply; not saved or spoken.");continue
        speaker=voice.Speech()
        try:speaker.speak(result["answer"],session.voice_name,session.rate)
        except KeyboardInterrupt:
            speaker.cancel();return
        except (ValueError,OSError,subprocess.SubprocessError) as exc:notice("Playback failed: "+str(exc))
