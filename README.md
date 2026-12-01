# Scene from clip

Give Claude Code a film clip and ten seconds of it. It rebuilds those seconds as a three.js scene made of blocks,
checks the scene against the clip frame by frame, and measures what it cannot judge by eye. The scene then works as
the layout guide for AI stills and AI video: it fixes the camera, the framing, the cuts and who is where in the
frame, which is exactly what a prompt is bad at.

This repository is a **skill for Claude Code** (`SKILL.md`), the tools it uses, and one worked example: a ten-second,
five-shot ski scene with a skier, a raptor and a T-rex, and the same scene with a robot on a snowboard swapped in.

There is no footage in here. You bring the clip; the tools fetch it to a folder git ignores.

## What you need

- [Claude Code](https://claude.com/claude-code)
- Node 18 or newer, `ffmpeg`, [`uv`](https://docs.astral.sh/uv/) (runs the Python tools and installs what each one
  needs), and [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) if your clip is on a video site
- Google Chrome (the renderer uses it; otherwise `npx playwright install chromium`)
- For the stills: an image model that takes an image plus text. The example used Gemini.
- For the footage: a video tool. The example used Kling (guide video + first still) and Google Vids (first + last
  still). Both work by hand in their web apps; a Kling API key is optional.

Tested on macOS. Nothing in it is Mac-only on purpose, but Linux and Windows are untested.

## Install the skill

Clone it into your Claude Code skills folder and install the two packages it needs:

```bash
git clone https://github.com/Florenz23/claude-code-movie-scenes ~/.claude/skills/scene-from-clip
```

```bash
cd ~/.claude/skills/scene-from-clip && npm install
```

Then, in Claude Code, in any project:

> Use the scene-from-clip skill. Clip: `<URL>`, from 1:42 to 1:52.

Claude fetches the range, finds the cuts, builds a first block scene and gives you a link to the player, where your
clip and the scene run side by side. From there it works through `SKILL.md`: a second agent compares every frame,
then position, camera, rotation and speed are measured, then stills, then video.

To use it in one project only, clone it to `<project>/.claude/skills/scene-from-clip` instead.

## Run the example

```bash
npm install
```

```bash
node tools/serve.mjs
```

Open <http://127.0.0.1:8770/player.html?spec=examples/ski/ski.json>. The scene plays alone: space to play, arrow
keys to step one frame, shift + arrow one second, the yellow ticks are the cuts. Change a number in
`examples/ski/ski.json` and the player reloads on that frame.

- The robot swap: `player.html?spec=examples/ski/ski-bolt.json&f=150`
- Natural colours instead of the block look: add `&look=real`
- Side by side with a reference clip: add `&ref=work/<name>/ref.mp4` (see `examples/ski/README.md` for the clip
  the ski scene was matched to)

Render it to frames and a video:

```bash
node render.mjs "scene.html?spec=examples/ski/ski.json" work/ski/render all --mp4 work/ski/render.mp4
```

## What is in here

```
SKILL.md                 the process, step by step, for Claude
scene.js                 the scene: a film set built from one JSON spec (format at the top of the file)
scene.html               one frame of a spec          player.html   clip and scene side by side, frame by frame
render.mjs               a spec -> PNG frames and MP4
examples/template.json   start a new scene here
examples/blocks/         a colour-coded block scene with one moving camera
examples/ski/            the worked example: ski.json, ski-bolt.json (the robot swap), track-init.json
prompts/                 the example's prompts for Gemini, Kling and Vids, word for word
tools/                   below
```

### The tools, one line each

| Tool | What it does |
|---|---|
| `fetch-clip.py` | A URL or file plus a time range → `work/<name>/ref.mp4` and every frame as a PNG. |
| `cuts.py` | Finds the cuts to the frame and draws a sheet to check them. |
| `grid.py` | One frame with a labelled grid, to read screen positions and start boxes off it. |
| `motion-track.py` | **The tracker.** A box per character per frame from one hand-set start box, plus the camera's pan, tilt, zoom and roll per shot. |
| `track-overlay.py` | Draws the tracked boxes on the frames, so the tracker is checked before its numbers are trusted. |
| `render-boxes.mjs` | The exact screen box of every scene object per frame, straight from three.js. |
| `motion-diff.py` | Reference boxes against scene boxes: the gap per frame as numbers and as curves. |
| `place.py` | Camera maths: the floor point behind a screen spot, the camera aim that puts a point on a screen spot. |
| `pose-yaw.py` | **The rotation.** Which way a person's body and head point, per frame, in the clip (MediaPipe) and in the scene (exact). |
| `blur-map.py` | **The blur map.** Where and when the picture suddenly loses sharpness: the fast beats. |
| `pair-sheets.py` | Every frame on contact sheets: the clip alone, or as pairs, reference above render, for the checking agent. |
| `frame-match.py` | Scores a generated image against its three.js frame, for colour-coded block scenes; recovers the camera. |
| `grab.sh` | Takes the next image that lands in Downloads, names it, and optionally scores it. |
| `serve.mjs` | The local server for the player. |
| `kling.py`, `kling-key.py` | Optional: send a shot to Kling's API, and store your key in a local `.env` git ignores. |

## What to expect

The tools were written while copying one clip, the ski example, and that is where they are proven. On your clip the
steps are the same, but expect to tune a threshold and to correct the tracker now and then; `SKILL.md` lists the
known limits. The scene gets you camera, framing and timing. It does not get you a finished film: the last stretch
is the stills, the prompts and a few tries.

## Your clip, your responsibility

The clip you copy is only measured against, on your machine. Nothing here uploads it, and the skill never sends a
frame of it to a model. What you do with the result, and whether you may show the original, is yours to decide.

## Licence

MIT, see `LICENSE`. three.js (MIT) and Playwright (Apache-2.0) are installed by `npm install`, not included.
