# The ski example

Ten seconds, five shots, 240 frames at 24 fps, cuts on frames 14, 89, 150 and 198. A woman ski racer stands on a
run in a pine forest; a raptor comes at her; a T-rex looks out of the trees, then steps out and roars as she leaves.

| File | What it is |
|---|---|
| `ski.json` | The scene: skier, raptor, T-rex, five camera shots, the forest. |
| `ski-bolt.json` | The same scene with Bolt, a pink robot on a snowboard, in her place. Camera, cuts and timing are untouched. |
| `track-init.json` | The start boxes the tracker was given on the reference clip, one per character per shot. |

Play it: `node tools/serve.mjs`, then <http://127.0.0.1:8770/player.html?spec=examples/ski/ski.json>.

## The reference clip

The scene was matched to ten seconds of a ski-run dinosaur spot: YouTube video `YPXzGSI6hHA`, from 1:42 to 1:52.
The clip is not in this repository. To see scene and clip side by side, fetch it yourself:

```bash
python3 tools/fetch-clip.py "https://www.youtube.com/watch?v=YPXzGSI6hHA" 1:42 1:52 ski
```

and open <http://127.0.0.1:8770/player.html?spec=examples/ski/ski.json&ref=work/ski/ref.mp4>.

Then the measuring tools run on it as they did during the build:

```bash
uv run tools/cuts.py work/ski/ref --sheet work/ski/cuts.jpg
uv run tools/motion-track.py work/ski/ref examples/ski/track-init.json work/ski/motion.json
uv run tools/track-overlay.py work/ski/ref work/ski/motion.json work/ski/overlay
node tools/render-boxes.mjs "scene.html?spec=examples/ski/ski.json" work/ski/boxes.json
uv run tools/motion-diff.py work/ski/motion.json work/ski/boxes.json work/ski/diff.png --map skier@1=skier head@2=skier.head raptor@4=raptor trex@5=trex
uv run tools/pose-yaw.py ref work/ski/ref work/ski/motion.json work/ski/yaw-ref.json --track skier@1 head@2 skier@4
uv run tools/pose-yaw.py render examples/ski/ski.json work/ski/yaw-render.json --object skier
uv run tools/pose-yaw.py diff work/ski/yaw-ref.json work/ski/yaw-render.json work/ski/yaw.png --cuts 0,14,89,150,198,240
uv run tools/blur-map.py work/ski/ref.mp4 --cuts 0,14,89,150,198,240 --sheet work/ski/blur.jpg
```

## How the numbers in ski.json were made

Not by hand. Each character was placed by casting a ray from that shot's camera through the screen spot measured in
the clip down to the snow, and each camera was aimed so a known point lands on its measured screen spot. That maths
is `tools/place.py`. The spec keeps the result: dense position keys per shot.

Things the spec does on purpose, which look like mistakes and are not:

- Characters jump to new marks at every cut. Each shot is staged on its own, like a film set.
- The raptor and the T-rex change size between shots (`scale_keys`). The guide has to match the size on screen;
  the clip itself cheats size from shot to shot.
- In shot 3 the T-rex floats, with its legs hidden in the pines. Only its head is in frame, on the measured spot.
- The skier's pose is rough. Pose, head turn and face went into the prompts (`prompts/`).
