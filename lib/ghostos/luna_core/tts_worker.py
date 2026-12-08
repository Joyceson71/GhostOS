"""One-shot, local Piper synthesis with WAV output on stdout."""
import io
from pathlib import Path
import sys
import wave

def main():
    from piper_tts import PiperVoice,SynthesisConfig
    model=Path(sys.argv[1])
    rate=int(sys.argv[2])
    if not 120<=rate<=220 or not model.is_file():raise ValueError("Invalid local voice configuration")
    text=sys.stdin.buffer.read(8193)
    if not text or len(text)>8192:raise ValueError("Speech input exceeds limit")
    text=text.decode("utf-8")
    if len(text)>1200:raise ValueError("Speech input exceeds character limit")
    voice=PiperVoice.load(str(model),use_cuda=False)
    buffer=io.BytesIO()
    with wave.open(buffer,"wb") as wav:
        voice.synthesize_wav(text,wav,syn_config=SynthesisConfig(length_scale=165/rate))
    data=buffer.getvalue()
    if not 44<len(data)<=12*1024*1024:raise ValueError("Invalid speech output")
    sys.stdout.buffer.write(data)

if __name__=="__main__":main()
