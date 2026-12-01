#!/usr/bin/env python3
"""Get the reference: a time range of a video -> a clean clip plus every frame as a PNG. You download it yourself; this
repository ships no footage.

  python3 tools/fetch-clip.py SOURCE START END NAME [--height 720] [--fps N] [--out DIR]

SOURCE  a video page URL (anything yt-dlp reads, e.g. YouTube), a direct link to a video file, or a local file
START, END  seconds (102 or 102.5) or m:ss (1:42); the range is cut exactly, not on keyframes
NAME    the work folder: work/NAME/ (or --out DIR)

Writes  work/NAME/ref.mp4        the range, no sound, constant frame rate (what player.html plays as ?ref=)
        work/NAME/ref/0000.png … every frame, numbered from 0 (frame f of the clip = f of the scene)
        work/NAME/clip.json      source, range, fps, frame count, size
A source faster than 32 fps is halved (60 -> 30, 50 -> 25): twice the frames measure nothing new. --fps overrides.
Needs ffmpeg; a page URL also needs yt-dlp (https://github.com/yt-dlp/yt-dlp).
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
from fractions import Fraction

def secs(s):
    p = [float(x) for x in str(s).split(':')]
    return sum(v * 60 ** i for i, v in enumerate(reversed(p)))

def run(cmd): 
    r = subprocess.run(cmd)
    if r.returncode: sys.exit(f'failed: {" ".join(cmd[:3])} …')

def probe(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=r_frame_rate,width,height', '-of', 'json', path],
                         capture_output=True, text=True, check=True).stdout
    s = json.loads(out)['streams'][0]; return float(Fraction(s['r_frame_rate'])), s['width'], s['height']

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('source'); ap.add_argument('start'); ap.add_argument('end'); ap.add_argument('name')
ap.add_argument('--height', type=int, default=720); ap.add_argument('--fps', type=float); ap.add_argument('--out')
a = ap.parse_args(); t0, t1 = secs(a.start), secs(a.end)
if t1 <= t0: sys.exit('END must be after START')
if not shutil.which('ffmpeg'): sys.exit('ffmpeg not found: install it first (macOS: brew install ffmpeg)')
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
out = a.out or os.path.join(root, 'work', a.name); frames = os.path.join(out, 'ref'); os.makedirs(frames, exist_ok=True)
for f in os.listdir(frames):
    if re.fullmatch(r'\d{4}\.png', f): os.remove(os.path.join(frames, f))

tmp = tempfile.mkdtemp(); src, ss = a.source, t0
is_file = os.path.exists(a.source); direct = re.search(r'\.(mp4|mov|mkv|webm|m4v)(\?|$)', a.source, re.I)
if not is_file and not direct:   # a video page: let yt-dlp fetch only the range (re-encoded at the cut points, so it is exact)
    if not shutil.which('yt-dlp'): sys.exit('yt-dlp not found: install it (pipx install yt-dlp, or brew install yt-dlp), or download the video yourself and pass the file')
    run(['yt-dlp', '-q', '--no-playlist', '--no-warnings', '-f', f'bv*[height<={a.height}]/b[height<={a.height}]/bv*/b', '--download-sections', f'*{t0}-{t1}',
         '--force-keyframes-at-cuts', '--remux-video', 'mkv', '-o', os.path.join(tmp, 'raw.%(ext)s'), a.source])
    got = [f for f in os.listdir(tmp) if f.startswith('raw.')]
    if not got: sys.exit('yt-dlp wrote no file')
    src, ss = os.path.join(tmp, got[0]), 0
fps, w, h = probe(src) if (is_file or not direct) else (None, None, None)
if fps is None:   # direct link: cut first, then look
    cut = os.path.join(tmp, 'cut.mkv'); run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t0), '-t', str(t1 - t0 + 1), '-i', src, '-an', '-c', 'copy', cut])
    fps, w, h = probe(cut)
    run(['ffmpeg', '-v', 'error', '-y', '-ss', str(max(0, t0 - 15)), '-t', str(t1 - t0 + 30), '-i', a.source, '-an', '-c', 'copy', cut])   # copy with a margin, cut exactly below
    src, ss = cut, min(t0, 15)
fps_out = a.fps or (fps / 2 if fps > 32 else fps); n = round((t1 - t0) * fps_out)
vf = f'fps={fps_out:.6f},scale=-2:{min(h, a.height)}'
ref = os.path.join(out, 'ref.mp4')
run(['ffmpeg', '-v', 'error', '-y', '-ss', str(ss), '-i', src, '-an', '-vf', vf, '-frames:v', str(n), '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p',
     '-g', '1', '-movflags', '+faststart', ref])   # every frame a keyframe: the player seeks to exact frames
run(['ffmpeg', '-v', 'error', '-y', '-i', ref, '-start_number', '0', os.path.join(frames, '%04d.png')])
shutil.rmtree(tmp, ignore_errors=True)
got = len([f for f in os.listdir(frames) if f.endswith('.png')]); _, W, H = probe(ref)
info = {'source': a.source, 'start': t0, 'end': t1, 'fps': round(fps_out, 3), 'frames': got, 'size': [W, H]}
json.dump(info, open(os.path.join(out, 'clip.json'), 'w'), indent=1)
print(f'{got} frames, {W}x{H}, {fps_out:.3f} fps  ->  {os.path.relpath(ref)}  and  {os.path.relpath(frames)}/0000.png …')
if got != n: print(f'note: expected {n} frames, got {got} (the source may be shorter than the range)')
