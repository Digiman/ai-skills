# Prompting video: shots, takes and chains

A video prompt is a shot description, not a treatment. The model can hold one
action and one camera move for a few seconds; everything else becomes drift.

## The shot skeleton

```
<subject and one action>, <scene and time of day>, <one camera move>,
<light and colour>, <lens, depth of field, grain>, <style>.
```

Example:

> A red paper kite lifts off a snowy field and climbs toward the treeline, the
> camera slowly tilts up to follow it, late afternoon sun low behind the trees,
> warm rim light on the snow, 35 mm lens, shallow depth of field, fine grain,
> cinematic live action.

One action: the kite lifts. One camera move: tilt up. Everything else is
appearance.

Avoid stacking actions ("he runs, turns, jumps and waves"). The model will
choose one and drop the others, usually the one you cared about.

## The character paragraph

Repeat the character description **verbatim** in every prompt where the
character appears. Do not paraphrase between shots:

> The character is a small snowman with three snowballs, a red conical hat with
> a white pompom, a carrot nose, two coal eyes, coal buttons and twig arms. The
> face has only the eyes and the carrot nose.

Paraphrasing is how a hat changes shape between shots. The same paragraph in
every prompt is cheaper than any amount of post-processing.

## Continuous take

A single take is the strongest tool for continuity: one generation, one
character, no cut. Write the whole story as **one camera path** with one action
per beat:

1. Open on the wide shot and say the camera never cuts.
2. Move the camera through each beat: push in, tilt up, descend, pull back.
3. Give each beat one action, not a sequence.
4. End with the final camera position and light.
5. Close with the character paragraph, the optics and the audio tail.

A 30-second take is a long prompt. Put it in a file and pass `--prompt-file`.
The model reads the whole thing; a shell argument will be mangled.

If the take is too long for the model, use a chain instead of cutting the story
into independent shots:

```bash
python3 <skill-dir>/scripts/video.py chain \
    prompts/chain_1.txt prompts/chain_2.txt prompts/chain_3.txt \
    --out-prefix clips/chain --model alibaba/wan-3.0 \
    --duration 10 --resolution 720p --first-frame references/hero.png
```

## Chain prompts

Each segment after the first starts from the previous last frame. The prompt
must say so, or the model may treat the frame as a new scene:

> Continuation of a single unbroken take. The camera keeps moving forward at
> the same speed; the character is the same as in the first frame; the light
> and optics are unchanged. <one action for this segment>.

Keep the character paragraph and the style/optics/audio tail identical across
all segments. Only the action and the camera position change.

The join starts from the exact last frame of segment N, and that frame is the
first frame of segment N+1. The model can re-render fine detail — snowflakes,
grain, a twig angle — so check the seam visually. It should not need a
dissolve; if it does, the prompt or the model is wrong.

## Extend

`extend` asks the provider to continue its own finished video instead of
starting a new clip from a still. It is verified on
`google/gemini-omni-1.1-flash` only:

```bash
python3 <skill-dir>/scripts/video.py generate \
    --prompt "continuation of the same shot: the camera keeps pushing in" \
    --task extend --previous-job-id <job-id> \
    --out clips/s1_long.mp4 --model google/gemini-omni-1.1-flash \
    --duration 3 --resolution 360p --audio
```

The prompt describes only what happens **next**. Repeat the scene, character
and audio sentences from the original so the continuation keeps them:

> Continuation of the same shot: the camera keeps pushing in slowly, the snow
> keeps falling, the snowman stays where it is, the warm light is unchanged.
> Sound: only natural forest sounds, no music, no voice, no singing.

Take `--model` and `--previous-job-id` from the original clip's sidecar: the
job must come from the same model. Leave out `--aspect` and `--size`; the
continuation inherits the frame.

The result is one file that contains the original and the new seconds, so the
join is the provider's. It re-renders the original part rather than copying it:
on a calm shot the extended file changed more from frame to frame than the
original did. Prefer `chain` when the first segment is already approved and
must not change.

## First and last frame

A first frame fixes identity and composition; a last frame fixes the
destination. Use them when the shot must start or end on a locked still:

```bash
python3 <skill-dir>/scripts/video.py generate \
    --prompt "the kite rises from the snow and drifts left" \
    --first-frame keyframes/s5a.png --last-frame keyframes/s5b.png \
    --out clips/s5.mp4 --model bytedance/seedance-2.0-mini \
    --duration 6 --resolution 720p
```

The prompt describes the **journey**, not the endpoints. Do not describe what
is already visible in the first frame; the model may duplicate it.

Not every model accepts a last frame. Check `frames` in `models`.

## Reference-to-video

`--ref` is a style/identity hint, not frame 0. Use it when the model has no
first-frame mode, or when the look matters more than the exact opening frame.
Support is provider-specific: Seedance accepted a reference, Veo Lite rejected
it with HTTP 400. Where a Veo model does take references, the limit is 8
seconds; use a first frame for longer clips.

Reference images are input images and may be charged. Check the model's SKU.

## Audio

If the model generates sound, ask for **natural ambience only**:

> Sound: only natural winter forest sounds — quiet wind and soft snow, no
> music, no voice, no singing.

The service has a copyright filter on generated audio. A request that implies
music or a voice can fail after the video is generated, with:

> The request failed because the output audio may be related to copyright
> restrictions.

If that happens, add the natural-sounds sentence and retry once, or use
`--no-audio` and add music in assembly. On Veo, sound costs more; on Seedance,
the measured price was the same.

## Drafts and finals

- **Draft** on the cheapest model that supports the mode. Check motion, timing
  and camera direction, not beauty.
- **Final** on the model that preserves identity and light. Use the locked
  keyframes as first frames and keep the shot count equal to what survived the
  draft.
- Do not run a final on a prompt that has never produced a readable draft.

A 30-second film at 720p costs roughly $1.80 (Wan 3.0 measured) to $4.60
(Seedance 2.5), plus reference stills. A retry multiplies that. The draft is
where the money is saved.

## Judging motion

Watch the clip once at normal speed, then pull frames 1, middle and last:

```bash
ffmpeg -y -v error -i clips/s1.mp4 -vf "select=eq(n\,0)+eq(n\,48)" -vsync vfr frame_%02d.png
```

- **Identity inside the clip** — hat, nose, proportions at frame 1 and frame 48.
- **Readable motion** — one sentence describes what moved.
- **No new objects** — an extra tree or a second prop means the prompt is
  overloaded.
- **Camera** — it moved the way the prompt asked, not the opposite drift.
- **Light continuity** — the warm source does not jump hue mid-clip.

If the identity drifts inside the clip, the model is too weak for that shot;
change the model, not the prompt.
