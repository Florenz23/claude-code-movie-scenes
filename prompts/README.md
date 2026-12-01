# The prompts, word for word

These are the prompts of the ski example exactly as they were sent. The files are unedited; lines starting with `#` are
the notes that were kept next to them during the build. Those notes mention build folders (`out/ski/…`,
`out/ski-real/stills/…`) that are not part of this repository: read them as "the three.js frame" and "the Gemini still"
of that frame number. Frame numbers are those of `examples/ski/ski.json` (240 frames, cuts on 14, 89, 150, 198).

| File | Sent to | Together with |
|---|---|---|
| `ski-stills.prompt.txt` | Gemini (image) | Image 1 = the three.js frame. The OPENING line plus one frame line per still, a new chat per still. For a shot's last still, the shot's first still was added as image 2 ("the same woman as image 2"). |
| `ski-shot1` … `ski-shot5.prompt.txt` | Kling 3.0 Omni | `@video_1` = the three.js render of that shot as a feature (guide) video, `@image_1` = the shot's first still as the first frame. 3 s, shot 2: 4 s. |
| `ski-shot2b`, `ski-shot3b`, `ski-shot5b.prompt.txt` | Kling 3.0 Omni | Second versions of the same shots: 3b gives the creature something to do, 2b and 5b are split into numbered beats. |
| `ski-vids.prompt.txt` | Google Vids | `@Image1` = the shot's first still, `@Image2` = its last still, nothing else. The HEADER line plus one shot line. Includes the beat versions (3b, 4b, 5b) and the robot version of shot 4. |
| `ski-bolt-stills.prompt.txt` | Gemini (image) | The character swap: the robot in the skier's place, shot 4. Not kept as a file during the build; copied from the build session's log, as typed. |

What worked and what did not, shot by shot, is in the Lessons section of [SKILL.md](../SKILL.md).
