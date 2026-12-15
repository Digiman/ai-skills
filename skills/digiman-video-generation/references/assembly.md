# Assembly: joining clips with stitch

`stitch` exists because joining generated clips by hand is where small,
expensive mistakes happen: a mixed frame rate, a missing audio stream, a
concat list that resolves relative paths from the wrong directory.

## What it does

```bash
python3 <skill-dir>/scripts/video.py stitch \
    --out out/final.mp4 clips/a.mp4 clips/b.mp4 clips/c.mp4 \
    --fps 24 --width 1280 --height 720
```

For every input it:

1. probes duration, size, fps and whether audio exists;
2. scales and pads to `--width` × `--height`, preserving aspect ratio;
3. sets `setsar=1` and a constant `--fps`;
4. converts to `yuv420p` and H.264;
5. adds a silent stereo track when the clip has no audio and audio is included;
6. joins the normalized clips with hard cuts or crossfades;
7. verifies the result with `ffprobe`.

The output is H.264 + AAC, `+faststart`, ready for playback.

## Concat vs crossfade

| Mode | Flag | When |
|---|---|---|
| Hard cuts | default | action cuts, chained segments, different shots of one scene |
| Crossfades | `--xfade 0.5` | independently generated clips whose join is visible; a deliberate dissolve |

A crossfade shortens the total:

```text
total = sum(clip lengths) - xfade * (clips - 1)
```

For three 4-second clips and 0.5 s transitions: `12 - 1.0 = 11.0 s`. The CLI
prints the expected duration before writing.

Crossfades hide a hard join but do not fix a character that changed. If the
character is different, regenerate; a dissolve only makes the difference
softer.

## Why every clip is re-encoded first

The concat demuxer requires identical codecs and parameters. Generated clips
are not identical: Wan returns 30 fps and 1268×724, Seedance 2.5 Flash returns
1270×726, some clips have audio and some do not. Normalizing each clip to the
same size, fps, pixel format and audio layout is the only reliable way to join
them.

The concat step itself is re-encoded rather than stream-copied. Stream copy
through the concat demuxer can produce a file whose `r_frame_rate` reports 120
fps even though the timestamps are 24 fps; some players and tools then behave
oddly. A final encode costs one more pass and produces clean metadata.

## Audio

- If **any** input has audio, the output keeps audio; clips without it get
  silence.
- `--no-audio` produces a silent video; useful when music is added later.
- Crossfades use `acrossfade` on the normalized tracks, so the audio joins do
  not click.
- `stitch` does **not** normalize loudness. If the clips have very different
  levels, run `loudnorm` in a separate pass or in the film pipeline.

## What stitch does not do

- **Titles.** A PNG overlay needs `-loop 1` and a bounded image input
  (`-t` before `-i`); that is a separate step in the film pipeline.
- **Music.** Add it after the cut is locked; generated ambience and music
  usually need a level decision.
- **Colour grading.** Normalization is not grading. If the palette drifts,
  fix the generation or grade in a dedicated pass.
- **Speed changes.** The clip plays at its own speed; `--fps` changes the
  container frame rate, not the motion speed.

## ffmpeg traps this avoids

**Concat list paths are resolved relative to the list file, not the shell's
working directory.** The script writes absolute paths into the list.

**A single still input needs `-loop 1` and a bounded duration.** Without
`-loop 1`, an overlay disappears after one frame; with `-loop 1` and no `-t`,
the output never ends. `-shortest` does not help because it watches input
streams, not the filter graph. This matters if a title is added later.

**`-c copy` after normalization is tempting but not always clean.** The final
concat is encoded; the intermediate normalization is already an encode, so the
cost is one more pass, not a generation.

## Verification

```bash
ffprobe -v error \
    -show_entries format=duration,size:stream=width,height,r_frame_rate,codec_type \
    -of default=nw=1 out/final.mp4
```

Check that duration is the expected total (minus transitions), the video codec
is H.264, the size is the requested one, and audio exists when expected.

Pull a frame at each join:

```bash
ffmpeg -y -v error -ss 3.9 -i out/final.mp4 -frames:v 1 join_1.png
ffmpeg -y -v error -ss 4.1 -i out/final.mp4 -frames:v 1 join_2.png
```

If the two frames are wildly different in light or identity, the join is the
problem, not the encode.

## Cleaning up

By default the temporary normalized clips are removed. `--keep-temp` keeps
them for inspection; the path is printed. `--force` allows overwriting an
existing output, which is otherwise refused.
