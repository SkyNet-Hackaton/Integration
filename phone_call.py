"""Voice page for the SkyNet CRM loopback server. Place beside serve_crm.py."""
import json
import os
from http.server import ThreadingHTTPServer
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from serve_crm import CORE, Handler

try:
    from skynet_voice_dialogue import spoken_reply
    from skynet_elevenlabs import openrouter_tts_payload
except ImportError:
    spoken_reply = None
    def openrouter_tts_payload(text, model, voice):
        payload = {'input':text, 'model':model, 'response_format':'mp3'}
        if voice:
            payload['voice'] = voice
        return payload

TTS_URL = 'https://openrouter.ai/api/v1/audio/speech'
TTS_MODEL = os.environ.get('OPENROUTER_TTS_MODEL', 'elevenlabs/eleven-flash-v2.5')
TTS_VOICE = os.environ.get('OPENROUTER_TTS_VOICE', 'sarah' if TTS_MODEL.startswith('elevenlabs/') else '')
PENDING_AUDIO = {}
AUDIO_LOCK = Lock()
GREETING = 'Здравствуйте, это Скайнет. Чем помочь?'
GREETING_AUDIO = None

PAGE = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Голосовая приёмная</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6ef;color:#18211c;font:16px/1.45 system-ui}main{max-width:560px;margin:auto;padding:24px 18px}h1{font-size:32px;line-height:1.1}button,input{font:inherit;border:1px solid #859087;border-radius:10px;padding:11px}button{background:white;cursor:pointer}#mic,#start{background:#175038;color:white}button:disabled{opacity:.5}li{margin:8px 0}ul{list-style:none;padding:0}p{min-height:1.5em}form{display:flex;gap:6px;margin-top:12px}input{width:100%;min-width:0}nav{display:flex;gap:8px;flex-wrap:wrap}a{color:#175038}
</style><main><a href="/" target="_blank" rel="noopener">Открыть CRM оператора ↗</a><h1>Голосовая приёмная SkyNet</h1>
<nav><button id="start">Начать разговор</button><button id="mic" disabled>Говорить</button><button id="end" disabled>Завершить</button><button id="retry" hidden>Повторить отправку</button></nav>
<p id="status" role="status">Разрешите микрофон, когда браузер запросит доступ.</p>
<audio id="voice" controls hidden aria-label="Озвучка ассистента"></audio>
<p id="audioStatus" role="status" hidden></p>
<ul id="log"></ul><form><input id="words" aria-label="Реплика" placeholder="Или продиктуйте с клавиатуры"><button id="send" disabled>Отправить</button></form></main>
<script>
const el=id=>document.getElementById(id);
const recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
const player=el('voice');
let audioURL=null;
let call=null,busy=false,rec=null,voiceTurn=0,pending=null;
function controls(){
 el('start').disabled=!!call||busy;
 el('end').disabled=!call||busy;
 el('mic').disabled=!call||busy||!!pending||!!rec||!recognition;
 el('send').disabled=!call||busy||!!pending||!!rec;
 el('retry').hidden=!pending||busy;
}
function line(who,text){const li=document.createElement('li');li.textContent=who+' · '+text;el('log').append(li);}
function stopAudio(){
 voiceTurn++;
 player.pause();player.removeAttribute('src');player.load();player.hidden=true;
 if(audioURL){URL.revokeObjectURL(audioURL);audioURL=null;}
 el('audioStatus').hidden=true;
}
function closeMic(){if(rec){const old=rec;rec=null;old.onresult=null;old.abort();}}
async function say(id,text){
 stopAudio();
 const stamp=voiceTurn, status=el('audioStatus');
 if(text && 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window){
  const utterance=new SpeechSynthesisUtterance(text);
  utterance.lang='ru-RU';
  utterance.rate=1.02;
  utterance.pitch=1;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
  status.hidden=true;
  return;
 }
 status.hidden=false;
 if(!id){status.textContent='Озвучка недоступна. Ответ есть на экране.';return;}
 status.textContent='Готовлю озвучку…';
 try {
  const response=await fetch('/phone-audio/'+encodeURIComponent(id),{cache:'no-store'});
  if(!response.ok)throw new Error('Audio '+response.status);
  const blob=await response.blob();
  if(stamp!==voiceTurn)return;
  audioURL=URL.createObjectURL(blob);player.src=audioURL;player.hidden=false;
  try {await player.play();if(stamp===voiceTurn)status.hidden=true;}
 catch {if(stamp===voiceTurn)status.textContent='Нажмите ▶ в плеере, чтобы услышать ответ.';}
 }catch {
  if(stamp===voiceTurn)status.textContent='Озвучка сейчас недоступна. Ответ есть на экране.';
 }
}
function eventToCore(type,text){
 if(busy||pending||!call)return;
 pending={type,call_id:call,event_id:crypto.randomUUID()};
 if(text)pending.text=text;
 void sendPending();
}
async function sendPending(){
 if(busy||!pending)return;
 const payload=pending;
 busy=true;controls();
 el('status').textContent='Отправляю реплику и жду ответ…';
 try{
  const r=await fetch('/phone-event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:AbortSignal.timeout(26000)});
  if(r.status>=400&&r.status<500&&r.status!==429){
   pending=null;
   if(payload.type==='call.started'||r.status===404||r.status===409)call=null;
   if(payload.text)el('words').value=payload.text;
   el('status').textContent=call?'Не удалось принять реплику. Проверьте текст и отправьте ещё раз.':'Разговор завершён. Нажмите «Начать разговор».';
   return;
  }
  if(!r.ok)throw new Error('HTTP '+r.status);
  const d=await r.json();pending=null;
  if(payload.text)line('Вы',payload.text);
  if(d.text){line('Ассистент',d.text);void say(d.audio_id,d.text);}
  el('status').textContent=d.request_ids?.length?'Карточка '+d.request_ids.join(', '):recognition?'Нажмите «Говорить» для следующей реплики.':'Продиктуйте реплику микрофону клавиатуры и нажмите «Отправить».';
  if(payload.type==='call.ended'||d.action==='end')call=null;
 }catch{
  el('status').textContent='Связь прервалась. Реплика сохранена в этой вкладке. Нажмите «Повторить отправку».';
 }
 finally{busy=false;controls();}
}
el('start').onclick=()=>{el('log').replaceChildren();call=crypto.randomUUID();eventToCore('call.started');};
el('end').onclick=()=>{closeMic();stopAudio();pending=null;eventToCore('call.ended');};
el('retry').onclick=()=>{void sendPending();};
el('mic').onclick=()=>{
 stopAudio();const r=new recognition();rec=r;r.lang='ru-RU';r.interimResults=false;controls();
 el('status').textContent='Слушаю…';
 r.onresult=e=>{if(rec!==r)return;rec=null;eventToCore('speech.final',e.results[0][0].transcript);};
 r.onerror=e=>{if(rec===r)el('status').textContent=e.error==='network'?'Распознавание в браузере недоступно. Можно написать ответ в поле.':'Микрофон: '+e.error+'. Можно ответить в поле.';};
 r.onend=()=>{if(rec===r){rec=null;if(el('status').textContent==='Слушаю…')el('status').textContent='Речь не распознана. Попробуйте ещё раз.';}controls();};
 try{r.start();}catch(e){rec=null;controls();el('status').textContent=e.message;}
};
document.querySelector('form').onsubmit=e=>{e.preventDefault();const t=el('words').value.trim();if(t&&call&&!busy&&!rec&&!pending){stopAudio();el('words').value='';eventToCore('speech.final',t);}};
controls();
</script></html>""".encode()


class PhoneHandler(Handler):
    def do_GET(self):
        if self.path.startswith('/phone-audio/'):
            return self.send_phone_audio()
        if self.path != '/call':
            return super().do_GET()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def send_phone_audio(self):
        if self.headers.get('Host') not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}:
            return self.error_json(403, 'Invalid host')
        audio_id = self.path.removeprefix('/phone-audio/')
        with AUDIO_LOCK:
            item = PENDING_AUDIO.pop(audio_id, None)
        if item is None or item[0] < monotonic():
            return self.error_json(404, 'Audio expired')
        key = os.environ.get('OPENROUTER_API_KEY')
        if not key:
            return self.error_json(503, 'Speech provider unavailable')
        global GREETING_AUDIO
        audio = GREETING_AUDIO if item[1] == GREETING else None
        if audio is None:
            payload = openrouter_tts_payload(item[1], TTS_MODEL, TTS_VOICE)
            request = Request(TTS_URL, data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
            request.add_unredirected_header('Authorization', f'Bearer {key}')
            limit = 2_000_000
            try:
                with build_opener(ProxyHandler({})).open(request,timeout=8) as response:
                    audio = response.read(limit+1)
            except OSError:
                return self.error_json(502, 'Speech provider unavailable')
            if not audio or len(audio)>limit:
                return self.error_json(502, 'Invalid audio')
            if item[1] == GREETING:
                GREETING_AUDIO = audio
        self.send_response(200)
        self.send_header('Content-Type','audio/mpeg')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)

    def do_POST(self):
        if self.path != '/phone-event':
            return super().do_POST()
        port = self.server.server_port
        hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
        host = self.headers.get('Host')
        if host not in hosts or self.headers.get('Origin') != f'http://{host}':
            return self.error_json(403, 'Invalid origin')
        if self.headers.get_content_type() != 'application/json':
            return self.error_json(415, 'JSON required')
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 16384:
                return self.error_json(413, 'Invalid request size')
            data = self.rfile.read(size)
            event = json.loads(data)
            if not isinstance(event, dict) or event.get('type') not in {'call.started', 'speech.final', 'call.ended'}:
                return self.error_json(400, 'Unsupported event')
        except (ValueError, UnicodeError):
            return self.error_json(400, 'Invalid payload')
        request = Request(CORE + '/v1/voice/events', data=data, headers={'Content-Type':'application/json'})
        try:
            with build_opener(ProxyHandler({})).open(request, timeout=23) as response:
                body = response.read()
        except HTTPError as error:
            return self.error_json(error.code, 'Core rejected event')
        except (OSError, URLError):
            return self.error_json(502, 'Core unavailable')
        reply = json.loads(body)
        if reply.get('text') and os.environ.get('OPENROUTER_API_KEY'):
            spoken_text = reply['text']
            if spoken_reply and reply.get('action') in ('listen','end'):
                spoken_text = spoken_reply(SimpleNamespace(**{'confirmation_id':None, **reply}))
            audio_id, now = token_urlsafe(18), monotonic()
            with AUDIO_LOCK:
                for expired in [k for k,(expiry,_) in PENDING_AUDIO.items() if expiry < now]:
                    PENDING_AUDIO.pop(expired)
                if len(PENDING_AUDIO) >= 128:
                    PENDING_AUDIO.pop(next(iter(PENDING_AUDIO)))
                PENDING_AUDIO[audio_id] = (now+90, spoken_text)
            reply['audio_id'] = audio_id
            body = json.dumps(reply,ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    print('Разговор http://127.0.0.1:8080/call · CRM http://127.0.0.1:8080/', flush=True)
    ThreadingHTTPServer(('127.0.0.1', 8080), PhoneHandler).serve_forever()
