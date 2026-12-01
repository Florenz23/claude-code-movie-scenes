#!/usr/bin/env python3
"""Kling Omni video: a per-shot three.js render as the guide video + the first still + a prompt -> footage.
Optional: everything here can also be done by hand in Kling's web app. Costs Kling units; needs your own API key.

Key: KLING_API_KEY (a console key from https://kling.ai/dev/api-key), read from your shell environment or from a
.env file in this folder (gitignored). Set it up and test it with: python3 tools/kling-key.py. The key is never printed.
(Fallback without it: KLING_ACCESS_KEY + KLING_SECRET_KEY as a signed JWT, which works for `costs` only.)
The guide video must be reachable by URL: Kling fetches it, there is no upload endpoint. Images can be local files.

  python3 tools/kling.py submit VIDEO_URL "prompt with @video_1 and @image_1" --video-type feature --first-frame STILL.jpg
        --duration 3 [--res 720p] [--tag name] [--model kling-3.0-omni|kling-o1] [--image IMG ...]
        VIDEO_URL - = no video (text + images only). --video-type feature = a new video that only follows the guide's
        camera and motion (what the example used); base = edit the guide video itself (keeps its look).
        --first-frame is @image_1; --image adds reference images (@image_2 ..., up to 4, URL or local file).
  python3 tools/kling.py wait TASK_ID work/NAME/kling/shot1.mp4     polls, downloads, prints the units charged
  python3 tools/kling.py sound TASK_ID clip.mp4 clip-sound.mp4 "sound effects prompt" [--bgm "music prompt"]
  python3 tools/kling.py image "prompt with @frame @face" work/NAME/img/name --ref frame=FRAME.png --ref face=photo.jpg [--n 1] [--res 2k] [--model kling-4.0]
  python3 tools/kling.py costs                                      free: spending of the last 90 days
"""
import os, sys, time, json, hmac, hashlib, base64, urllib.request, urllib.error, argparse

BASE = os.environ.get('KLING_BASE', 'https://api-singapore.klingai.com')

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
ENV = os.path.join(ROOT, '.env')   # this repository's own .env: gitignored, never committed

def read_env():
    """Kling keys: the shell environment first, then the .env in this folder. Never printed."""
    env = {}
    if os.path.exists(ENV):
        for l in open(ENV):
            if '=' in l and not l.lstrip().startswith('#'):
                k, v = l.strip().split('=', 1); env[k.strip()] = v.strip().strip('"\'')
    for k in ('KLING_API_KEY', 'KLING_ACCESS_KEY', 'KLING_SECRET_KEY'):
        if os.environ.get(k): env[k] = os.environ[k]
    return env

def token():
    env = read_env()
    if env.get('KLING_API_KEY'): return env['KLING_API_KEY']   # the omni-video API only takes a console API key, not AK/SK
    if not (env.get('KLING_ACCESS_KEY') and env.get('KLING_SECRET_KEY')): sys.exit('no Kling key: set KLING_API_KEY in your environment, or run python3 tools/kling-key.py')
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d, separators=(',', ':')).encode()).rstrip(b'=')
    now = int(time.time()); h, p = b({'alg': 'HS256', 'typ': 'JWT'}), b({'iss': env['KLING_ACCESS_KEY'], 'exp': now + 1800, 'nbf': now - 5})
    sig = base64.urlsafe_b64encode(hmac.new(env['KLING_SECRET_KEY'].encode(), h + b'.' + p, hashlib.sha256).digest()).rstrip(b'=')
    return (h + b'.' + p + b'.' + sig).decode()

def call(method, path, body=None):
    r = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body else None,
                               headers={'Authorization': 'Bearer ' + token(), 'Content-Type': 'application/json'})
    try: return json.loads(urllib.request.urlopen(r, timeout=60).read())
    except urllib.error.HTTPError as e: sys.exit(f'HTTP {e.code}: {e.read().decode()}')

def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    s = sp.add_parser('submit'); s.add_argument('video_url'); s.add_argument('prompt'); s.add_argument('--duration', type=int, default=5)
    s.add_argument('--res', default='720p'); s.add_argument('--model', default='kling-3.0-omni', choices=['kling-o1', 'kling-3.0-omni']); s.add_argument('--tag'); s.add_argument('--image', action='append', default=[])
    s.add_argument('--video-type', default='feature', choices=['base', 'feature'])
    s.add_argument('--first-frame')   # image that opens the clip (@image_1); refs then start at @image_2   # base = edit this video (keeps its look); feature = new video that only follows its camera and motion
    w = sp.add_parser('wait'); w.add_argument('task_id'); w.add_argument('out')
    so = sp.add_parser('sound'); so.add_argument('task_id'); so.add_argument('video'); so.add_argument('out'); so.add_argument('sfx')
    so.add_argument('--bgm', default=''); so.add_argument('--video-url')
    im = sp.add_parser('image'); im.add_argument('prompt'); im.add_argument('out'); im.add_argument('--ref', action='append', default=[])
    im.add_argument('--n', type=int, default=1); im.add_argument('--res', default='2k'); im.add_argument('--model', default='kling-4.0'); im.add_argument('--aspect', default='16:9')
    sp.add_parser('costs'); a = ap.parse_args()
    if a.cmd == 'image':   # Kling Image: prompt + named reference images -> stills
        img = lambda u: u if u.startswith('http') else base64.b64encode(open(u, 'rb').read()).decode()
        contents = [{'type': 'prompt', 'text': a.prompt}] + [{'type': 'refer_image', 'url': img(r.split('=', 1)[1]), 'id': r.split('=', 1)[0]} for r in a.ref]
        r = call('POST', f'/image-generation/{a.model}', {'contents': contents, 'settings': {'result_type': 'single', 'n': a.n, 'resolution': a.res, 'aspect_ratio': a.aspect}})
        tid = r['data']['id']; print('image task', tid, flush=True)
        while True:
            d = call('GET', f'/tasks?task_ids={tid}')['data'][0]; print(time.strftime('%H:%M:%S'), d['status'], flush=True)
            if d['status'] in ('succeeded', 'failed'): break
            time.sleep(5)
        if d['status'] == 'failed': sys.exit('failed: ' + str(d.get('message')))
        os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
        for i, o in enumerate(x for x in d['outputs'] if x.get('type') == 'image'):
            urllib.request.urlretrieve(o['url'], f'{a.out}-{i + 1}.png'); print('saved', f'{a.out}-{i + 1}.png')
        print('billing:', json.dumps(d.get('billing'))); return
    if a.cmd == 'sound':   # second step: Video to Audio on a finished Kling clip, then mux the sound onto our downloaded mp4
        if a.video_url: src = {'video_url': a.video_url}
        else:
            d = call('GET', f'/tasks?task_ids={a.task_id}')['data'][0]
            src = {'video_id': next(o['id'] for o in d['outputs'] if o.get('type') == 'video')}
        r = call('POST', '/v1/audio/video-to-audio', {**src, 'sound_effect_prompt': a.sfx[:200], 'bgm_prompt': a.bgm[:200]})
        tid = r['data']['task_id']; print('audio task', tid, flush=True)
        while True:
            d = call('GET', f'/v1/audio/video-to-audio/{tid}')['data']; print(time.strftime('%H:%M:%S'), d['task_status'], flush=True)
            if d['task_status'] in ('succeed', 'failed'): break
            time.sleep(10)
        if d['task_status'] == 'failed': sys.exit('failed: ' + str(d.get('task_status_msg')))
        au = d['task_result']['audios'][0]; wav = a.out.rsplit('.', 1)[0] + '.wav'
        urllib.request.urlretrieve(au.get('url_wav') or au['url_mp3'], wav)
        import subprocess
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.video, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-shortest', a.out], check=True)
        print('saved', a.out, '| units:', d.get('final_unit_deduction')); return
    if a.cmd == 'submit':
        contents = [{'type': 'prompt', 'text': a.prompt}] + ([{'type': a.video_type + '_video', 'url': a.video_url, 'id': 'video_1'}] if a.video_url != '-' else [])
        img = lambda u: u if u.startswith('http') else base64.b64encode(open(u, 'rb').read()).decode()   # local file -> base64
        if a.first_frame: contents.append({'type': 'first_frame', 'url': img(a.first_frame), 'id': 'image_1'})
        k0 = 2 if a.first_frame else 1
        contents += [{'type': 'refer_image', 'url': img(u), 'id': f'image_{i + k0}'} for i, u in enumerate(a.image)]
        body = {'contents': contents, 'settings': {'resolution': a.res, 'aspect_ratio': '16:9', 'duration': a.duration, 'audio': 'off'}}
        if a.model == 'kling-3.0-omni' and a.video_url != '-': body['settings']['multi_shot'] = a.video_type == 'feature'   # base_video: no multi-shot; feature_video: a multi-shot reference needs true
        if a.tag: body['options'] = {'external_task_id': f'{a.tag}-{int(time.time())}'}
        print(json.dumps(call('POST', f'/omni-video/{a.model}', body), indent=1))
    elif a.cmd == 'wait':
        while True:
            d = call('GET', f'/tasks?task_ids={a.task_id}')['data'][0]; print(time.strftime('%H:%M:%S'), d['status'], flush=True)
            if d['status'] in ('succeeded', 'failed'): break
            time.sleep(15)
        if d['status'] == 'failed': sys.exit('failed: ' + str(d.get('message')))
        url = next(o['url'] for o in d['outputs'] if o.get('type') == 'video'); os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
        urllib.request.urlretrieve(url, a.out); print('saved', a.out)
        print('billing:', json.dumps(d.get('billing')))
    else:
        now = int(time.time()); print(json.dumps(call('GET', f'/account/costs?start_time={(now - 90 * 86400) * 1000}&end_time={now * 1000}'), indent=1))

if __name__ == '__main__': main()
