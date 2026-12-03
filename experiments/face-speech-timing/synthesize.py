"""Original synthetic utterances, provider-native IPA timing and audio.
No third-party recordings or cloned voices; runtime synthesis only.
"""
import ctypes as C
import ctypes.util, hashlib, json, pathlib, sys, wave
import unicodedata
OUT=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else "face-speech-evidence")
OUT.mkdir(parents=True,exist_ok=True)
class EventId(C.Union):
    _fields_=[("number",C.c_int),("name",C.c_void_p),("string",C.c_char*8)]
class Event(C.Structure):
    _fields_=[("type",C.c_int),("unique_identifier",C.c_uint),("text_position",C.c_int),("length",C.c_int),("audio_position",C.c_int),("sample",C.c_int),("user_data",C.c_void_p),("id",EventId)]
cbtype=C.CFUNCTYPE(C.c_int,C.POINTER(C.c_short),C.c_int,C.POINTER(Event))
lib=C.CDLL(ctypes.util.find_library("espeak-ng") or "libespeak-ng.so.1")
lib.espeak_Initialize.argtypes=[C.c_int,C.c_int,C.c_char_p,C.c_int]
lib.espeak_Initialize.restype=C.c_int
lib.espeak_SetSynthCallback.argtypes=[cbtype]
lib.espeak_SetVoiceByName.argtypes=[C.c_char_p]
lib.espeak_SetVoiceByName.restype=C.c_int
lib.espeak_SetParameter.argtypes=[C.c_int,C.c_int,C.c_int]
lib.espeak_SetParameter.restype=C.c_int
lib.espeak_Synth.argtypes=[C.c_void_p,C.c_size_t,C.c_uint,C.c_int,C.c_uint,C.c_uint,C.POINTER(C.c_uint),C.c_void_p]
lib.espeak_Synth.restype=C.c_int
lib.espeak_Info.argtypes=[C.POINTER(C.c_char_p)]
lib.espeak_Info.restype=C.c_char_p
lib.espeak_Terminate.restype=C.c_int
SAMPLES=[]
UTTERANCES=[
 ("en-us","en-01","Please bring me a warm cup of tea."),
 ("en-us","en-02","Five bright birds flew over the river."),
 ("de","de-01","Bitte bring mir eine Tasse warmen Tee."),
 ("de","de-02","Fünf Vögel fliegen über die Brücke."),
 ("th","th-01","สวัสดีค่ะ วันนี้อากาศดี"),
 ("th","th-02","ขอน้ำหนึ่งแก้ว ขอบคุณครับ"),
]
rate=lib.espeak_Initialize(2,60,None,0x8003)
assert 8000<=rate<=48000,rate
version=lib.espeak_Info(None).decode()
pcm=bytearray()
events=[]
errors=[]
@cbtype
def callback(wav,count,ev):
    try:
        if count:
            assert wav and 0<count<100000
            pcm.extend(C.string_at(wav,count*2))
        if ev:
            for i in range(4096):
                e=ev[i]
                if not e.type:break
                if e.type==7:
                    phone=bytes(e.id.string).decode("utf-8","strict")
                    events.append({"ipa":phone,"at_ms":e.audio_position,"text_position":e.text_position})
            else:raise ValueError("Unterminated event list")
        return 0
    except Exception as exc:
        errors.append(str(exc))
        return 1
lib.espeak_SetSynthCallback(callback)
try:
    for language,uid,phrase in UTTERANCES:
        pcm.clear();events.clear();errors.clear()
        if lib.espeak_SetVoiceByName(language.encode())!=0:
            SAMPLES.append({"id":uid,"language":language,"status":"VOICE_UNAVAILABLE"})
            continue
        assert lib.espeak_SetParameter(1,155,0)==0
        data=phrase.encode("utf-8")+b"\0"
        buf=C.create_string_buffer(data)
        assert lib.espeak_Synth(buf,len(data),0,1,0,1|0x1000,None,None)==0
        assert not errors,errors
        assert len(pcm)>rate//2 and len(pcm)%2==0
        duration=len(pcm)//2*1000/rate
        assert duration<20000 and len(events)>2
        assert all(0<=e["at_ms"]<=duration+1 for e in events),events
        assert all(a["at_ms"]<=b["at_ms"] for a,b in zip(events,events[1:])),events
        name=uid+".wav"
        with wave.open(str(OUT/name),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes(pcm)
        assert (OUT/name).stat().st_size>44
        with wave.open(str(OUT/name),"rb") as w:
            assert w.getnframes()==len(pcm)//2 and w.getframerate()==rate
        SAMPLES.append({"id":uid,"language":language,"text":phrase,"status":"AUDIO_TIMED","sample_rate_hz":rate,"sample_count":len(pcm)//2,"duration_ms":duration,"audio_file":name,"wav_sha256":hashlib.sha256((OUT/name).read_bytes()).hexdigest(),"events":list(events)})
finally:
    lib.espeak_Terminate()
report={"schema":"oneirifact.rdte.tts-events/v1","engine":"eSpeak NG","engine_version":version,"scope":"synthetic provider timing, not observed human alignment","samples":SAMPLES}
(OUT/"audio-events.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"engine":version,"samples":[{"id":s["id"],"status":s["status"],"phones":len(s.get("events",[])),"duration_ms":s.get("duration_ms")} for s in SAMPLES]},ensure_ascii=False))
assert all(any(s["language"]==l and s["status"]=="AUDIO_TIMED" for s in SAMPLES) for l in ("en-us","de")), "Required EN/DE voices unavailable"
