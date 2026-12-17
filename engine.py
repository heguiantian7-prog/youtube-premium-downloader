"""YouTube Premium only. The only persistent outputs are verified MKV files."""
import sys, os, re, json, shutil, tempfile, signal, subprocess, time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
import yt_dlp

class Problem(Exception): pass
class Reader(yt_dlp.YoutubeDL):
    def save_cookies(self):
        # Leave the user's input unchanged on exit.
        pass

class Silent:
    def debug(self,*a): pass
    warning=error=debug

def emit(**data):
    print(json.dumps(data,ensure_ascii=False),flush=True)

def normalize(raw, playlist):
    p=urlsplit(raw.strip())
    if p.scheme!='https' or p.hostname not in ('youtube.com','www.youtube.com','music.youtube.com','m.youtube.com','youtu.be'):
        raise Problem('https:// で始まる YouTube の URL を指定してください。')
    q=parse_qs(p.query)
    if playlist:
        key=q.get('list',[''])[0]
        if not re.fullmatch('[A-Za-z0-9_-]{2,150}',key):
            raise Problem('再生リストの URL（list= を含むもの）が必要です。')
        return 'https://www.youtube.com/playlist?list='+key
    key=q.get('v',[''])[0]
    if p.hostname=='youtu.be' or p.path.startswith(('/shorts/','/embed/','/live/')):
        key=p.path.strip('/').split('/')[-1]
    if not re.fullmatch('[A-Za-z0-9_-]{11}',key):
        raise Problem('動画の URL を指定するか、「再生リスト」に切り替えてください。')
    return watch(key)

def watch(key): return 'https://www.youtube.com/watch?v='+key

def codec(f):
    name=f.get('vcodec') or ''
    return 'VP9' if name.startswith(('vp09','vp9')) else 'AV1' if name.startswith(('av01','av1')) else 'H.264' if name.startswith('avc') else name

def good(f):
    return not f.get('has_drm') and not any(s in (f.get('format_note') or '').lower() for s in ('damaged','missing pot','ai-upscaled')) and f.get('url') and f.get('protocol') in ('https','m3u8_native','http_dash_segments')

def premium(f):
    return (good(f) and f.get('height')==1080 and f.get('acodec')=='none'
            and {'356':'VP9','616':'VP9','721':'AV1'}.get(f['format_id'].split('-')[0])==codec(f)
            and codec(f) in ('VP9','AV1'))

def rate(f): return f.get('vbr') or f.get('tbr') or 0

def describe(f):
    r=rate(f)
    return codec(f)+'  ·  '+(f'{r/1000:.2f} Mbps' if r else '速度不明')+'  ·  '+f['format_id']

def choose(info,preference):
    if info.get('live_status') in ('is_live','is_upcoming','post_live'):
        raise Problem('ライブ配信は対象外です。')
    fs=info.get('formats',[])
    opts=[f for f in fs if premium(f)]
    standard=[f for f in fs if good(f) and f.get('height')==1080 and f.get('vcodec')!='none' and not premium(f) and 'premium' not in (f.get('format_note') or '').lower()]
    audio=[f for f in fs if good(f) and f.get('vcodec')=='none' and f.get('acodec') not in (None,'none') and f.get('ext') in ('m4a','webm','mp4')]
    best=max(opts,key=lambda f:(codec(f)==preference,rate(f),f['format_id'].startswith('356')),default=None)
    base=max(standard,key=lambda f:(best is not None and codec(f)==codec(best),rate(f)),default=None)
    sound=max(audio,key=lambda f:(f.get('language_preference') or 0,'drc' not in f['format_id'],f.get('abr') or rate(f)),default=None)
    emit(title=info.get('title') or info['id'],premium=describe(best) if best else '検出なし',
         normal=describe(base) if base else '検出なし',audio=(sound['acodec']+'  ·  '+str(round(sound.get('abr') or rate(sound)))+' kbps') if sound else '検出なし',
         variants='  /  '.join(dict.fromkeys(describe(f) for f in opts if f!=best)))
    if not best: raise Problem('拡張ビットレート版を確認できません。通常版は保存しません。')
    if not sound: raise Problem('結合できる音声がありません。')
    return best,sound

def command(args):
    p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    try:
        out=p.communicate()[0]
        if p.returncode: raise Problem('メディア処理に失敗しました。ファイルと空き容量を確認してください。')
        return out.decode().strip()
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()

def inspect(path,spec):
    return json.loads(command(['ffprobe','-v','error','-select_streams',spec,'-show_entries','stream=codec_name,height,width:format=duration','-of','json',str(path)]))

def digest(path,spec):
    val=command(['ffmpeg','-v','error','-xerror','-i',str(path),'-map','0:'+spec,'-c','copy','-f','hash','-hash','sha256','-'])
    if not re.fullmatch('SHA256=[0-9A-Fa-f]{64}',val):raise Problem('照合に失敗しました。')
    return val[7:]

def merge(v,a,target,expected,duration):
    emit(message='再エンコードせずに結合中',progress=0.77)
    command(['ffmpeg','-v','error','-xerror','-n','-i',str(v),'-i',str(a),'-map','0:v:0','-map','1:a:0','-c','copy',str(target)])
    meta=inspect(target,'v:0')
    video=meta['streams'][0]
    if video.get('height')!=1080 or video.get('codec_name')!=expected.lower():
        raise Problem('映像の解像度またはコーデックが一致しません。')
    if duration and abs(float(meta['format']['duration'])-duration)>max(3,duration*.005):
        raise Problem('再生時間が一致しません。')
    result={}
    for src,spec,label,key,step in ((v,'v:0','映像','vhash',.84),(a,'a:0','音声','ahash',.94)):
        emit(message=label+'の SHA-256 を照合中',progress=step)
        before=digest(src,spec)
        if digest(target,spec)!=before: raise Problem(label+'の照合に失敗したため保存を中止しました。')
        result[key]=before
    return result

def publish(src,folder,title,key):
    safe=re.sub(r'[/\\:\x00-\x1f\x7f]','_',title).strip(' .') or 'Video'
    safe=safe.encode()[:165].decode(errors='ignore')
    for n in range(1,10001):
        suffix='' if n==1 else f' ({n})'
        dst=folder/f'{safe} [{key}] Premium{suffix}.mkv'
        try: os.link(src,dst)
        except FileExistsError:continue
        except OSError:
            try: f=dst.open('xb')
            except FileExistsError:continue
            try:
                with f,src.open('rb') as original:shutil.copyfileobj(original,f)
            except BaseException:
                dst.unlink(missing_ok=True)
                raise
        return dst
    raise Problem('同名のファイルが多すぎます。')

class Meter:
    start=span=last=0
    def __call__(self,d):
        if d.get('status')!='downloading' or time.monotonic()-self.last<.25:return
        self.last=time.monotonic()
        done=d.get('downloaded_bytes',0)
        size=d.get('total_bytes') or d.get('total_bytes_estimate') or 0
        emit(progress=self.start+self.span*min(1,done/size if size else 0),message=self.label+f'  {done/1048576:.1f} MB')

def save(ydl,meter,info,video,audio,folder):
    with tempfile.TemporaryDirectory(dir=folder,prefix='.ypd-') as td:
        paths=[]
        for stream,label,offset,span in ((video,'映像を取得中',.04,.58),(audio,'音声を取得中',.62,.14)):
            meter.start,meter.span,meter.label=offset,span,label
            emit(message=label,progress=offset)
            ext=stream['ext']
            if ext not in ('webm','mp4','m4a'):raise Problem('未対応のコンテナです。')
            path=Path(td)/f'{len(paths)}.{ext}'
            data={k:info[k] for k in ('id','title','duration','extractor','extractor_key','webpage_url') if k in info}
            data.update(stream)
            ok,_=ydl.dl(str(path),data)
            if not ok or not path.is_file() or path.stat().st_size<1:raise Problem('取得が完了しませんでした。')
            if stream.get('filesize') and stream['protocol']=='https' and path.stat().st_size!=stream['filesize']:
                raise Problem('受信サイズが一致しません。')
            paths.append(path)
        out=Path(td)/'verified.mkv'
        hashes=merge(*paths,out,codec(video),info.get('duration'))
        path=publish(out,folder,info.get('title') or info['id'],info['id'])
        emit(path=str(path),**hashes)

def explain(e):
    if isinstance(e,Problem):return str(e)
    if isinstance(e,PermissionError):return '保存先へのアクセス権を確認してください。'
    if isinstance(e,OSError) and e.errno==28:return '保存先の空き容量が不足しています。'
    s=str(e).lower()
    if 'sign in' in s or 'login' in s or 'bot' in s:return 'YouTube でログイン確認が必要です。アカウント設定を確認してください。'
    if '403' in s:return 'YouTube が取得を拒否しました（403）。'
    if 'private' in s or 'unavailable' in s:return '動画が非公開か、利用できません。'
    if 'timeout' in s or 'timed out' in s:return '接続がタイムアウトしました。'
    return '取得に失敗しました。接続または動画の公開状態を確認してください。' if isinstance(e,yt_dlp.utils.DownloadError) else '処理に失敗しました（'+type(e).__name__+'）。'

def main(req):
    playlist=req['playlist']
    url=normalize(req['url'],playlist)
    folder=Path(req['folder'])
    if not folder.is_dir():raise Problem('保存先フォルダを選び直してください。')
    for tool in ('ffmpeg','ffprobe','deno'):
        if not shutil.which(tool):raise Problem(tool+' が見つかりません。')
    meter=Meter()
    opts=dict(quiet=True,no_warnings=True,noprogress=True,logger=Silent(),progress_hooks=[meter],
              noplaylist=True,extract_flat='in_playlist',socket_timeout=18,retries=2,fragment_retries=2,
              skip_unavailable_fragments=False,ignoreerrors=False,overwrites=False,js_runtimes={'deno':{}},
              cachedir=False)
    if req.get('settings'):
        # Only the local user's existing yt-dlp authentication setting is delegated to yt-dlp.
        try:
            from yt_dlp.utils import Config
            args=Config.read_file(req['settings'])
            cfg,_=yt_dlp.options.create_parser().parse_args(args)
            if not cfg.cookiefile or not Path(cfg.cookiefile).expanduser().is_file(): raise ValueError()
            opts['cookiefile']=str(Path(cfg.cookiefile).expanduser())
        except (Exception,SystemExit):
            raise Problem('この yt-dlp 設定には利用可能なログイン設定がありません。')
    with Reader(opts) as ydl:
        if playlist:
            emit(message='再生リストを確認中')
            entries=ydl.extract_info(url,download=False).get('entries',[])
            urls=list(dict.fromkeys(watch(e['id']) for e in entries if e and re.fullmatch('[A-Za-z0-9_-]{11}',e.get('id') or '')))
            if not urls:raise Problem('再生リストに利用できる動画がありません。')
        else:urls=[url]
        count=0
        for i,item in enumerate(urls,1):
            emit(index=i,total=len(urls),progress=.01,title=item.split('=')[-1],message='配信形式を確認中',normal='',premium='',audio='',variants='',vhash='',ahash='')
            try:
                info=ydl.extract_info(item,download=False)
                video,audio=choose(info,req['preference'])
                if req['download']:save(ydl,meter,info,video,audio,folder)
                count+=1
                emit(progress=1,message='照合・保存完了' if req['download'] else 'Premium 版を検出',passed=True)
            except Exception as e:
                emit(message=explain(e),passed=False)
        emit(done=True,count=count,total=len(urls))

if __name__=='__main__':
    def cancel(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
    try:main(json.loads(sys.stdin.readline()))
    except KeyboardInterrupt:sys.exit(130)
    except Exception as e:emit(error=explain(e));sys.exit(1)
