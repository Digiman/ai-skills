# Prompting and consistency recipes

The prompt is only half the work. The other half is the reference set and the
order in which it is passed.

## The prompt skeleton

```
<subject and action>, <composition and shot size>, <location and time of day>,
<materials and surfaces>, <light direction and colour temperature>, <lens,
depth of field, grain>, <style reference>.
```

Keep one prompt for one image. If the prompt needs three sentences of "and
then", it is a storyboard, not a still.

**Positive phrasing.** Say what is there, not what is absent:

- weak: "a snowman with no mouth and no smile"
- better: "a snowman whose face is two coal eyes and a carrot nose"

The first formulation invites the model to draw a mouth so it can negate it.
The same applies to props and clothing: name the red hat, not the absence of a
blue one.

**Text in the image.** Quote the exact string, say where it goes, and read the
result character by character. The limit depends on the model: on
`gemini-2.5-flash-image` a 60-character Russian line rendered exactly, while a
two-line 100-character greeting garbled; on `gemini-nano-banana-3` the same
two-line greeting rendered exactly at 1K. Start with one short line, and only
try longer text after a cheap test. Do not write the aspect ratio (`1:1`,
`9:16`) in the prompt: the model can render it as a label in the corner.
Quotes in the prompt (`«...»`) are rendered as quotes; remove them if you do
not want them. If text must be pixel-exact or use a brand font, generate the
art without text and set the type in Blender, ffmpeg or a design tool.

## Consistency: the reference order

The first reference is the strongest instruction. Use it for composition, not
for identity:

| Slot | Image | What it fixes |
|---|---|---|
| 1 | previz frame or locked keyframe | camera, blocking, shot size, where objects are |
| 2 | canonical character portrait | face, hat, proportions, colours |
| 3+ | prop or location reference | a specific object the frame cannot describe |

```bash
python3 <skill-dir>/scripts/image.py generate \
    --prompt-file prompts/s4a.txt --model google/gemini-nano-banana-3 \
    --ref renders/frame_0360.png keyframes/character.png \
    --out keyframes/s4a.png --aspect 16:9 --resolution 1K
```

Four things break consistency every time:

1. **No character reference.** The model invents the character again in every
   shot: proportions, hat and face drift.
2. **Reference order reversed.** The model treats the character portrait as a
   composition reference and puts the character where the portrait was.
3. **A reference for something already in the frame.** The object is drawn
   twice, or moved earlier than the story allows.
4. **A character in the composition reference.** The model draws the first
   reference's character and ignores the portrait. Use a composition frame
   without the character, or a locked keyframe as the first reference.

The second reference is followed loosely. Measured on `gemini-2.5-flash-image`
with a character-free composition frame: scene, snowball count and buttons
matched the portrait; the hat shape and the face did not. State the character's
features in the prompt as well as in the reference, and check the result
against the portrait.

The source frame counts toward the model's reference limit. On a model with a
limit of 3, a previz frame plus a character leaves one slot. Spend it on the
one prop that cannot be described; describe the rest in words.

## Frame selection

Choose a frame where the action is readable, not the instant it happens.

- A landing: take the frame **before** contact. At contact, the model may draw
  both the falling object and the landed one.
- A turn: take the frame where the face is in three-quarter view, not the
  profile at the cut.
- An entrance: take the frame where the subject is fully inside the frame.

If the previz has no such frame, render one specifically for the keyframe.

## Character sheet

Generate the canonical portrait once, review it, and then freeze it. It is the
second reference in every shot where the character appears. Do not regenerate
it casually; a new portrait resets the identity of the whole film.

A useful character sheet shows:

- front and three-quarter views at the same scale;
- the silhouette against a flat background;
- the exact colours of clothing and props;
- the face with only the features that exist.

## Batch manifest

```json
{
  "defaults": {
    "model": "google/gemini-nano-banana-3",
    "aspect": "16:9",
    "resolution": "1K",
    "out_dir": "keyframes"
  },
  "items": [
    {
      "name": "s1",
      "prompt_file": "prompts/s1.txt",
      "refs": ["renders/frame_0060.png", "keyframes/tree_unlit.png"]
    },
    {
      "name": "s2",
      "prompt_file": "prompts/s2.txt",
      "refs": ["renders/frame_0190.png", "keyframes/character.png"]
    }
  ]
}
```

Paths inside the manifest are relative to the **manifest file**, not the shell's
working directory. That makes the set movable as a folder. `out` can be given
explicitly instead of `out_dir` + `name`.

## Judging a set

Put all stills in one row at the same width.

- **Silhouette** — downscale to 200 px and look from a distance. Hat, shoulders
  and prop shapes must match.
- **Palette** — the warm source is the same hue in every still; the cold field
  is the same cold.
- **Composition** — the subject occupies the same third of the frame as in the
  previz.
- **Text** — read it, do not glance at it.

If the character is not recognisable without reading the prompt, fix it here.
Video will only make the drift worse.

## Retry policy

- **Gemini STOP** — reword once. If it fails again, change the concept or the
  model; do not hammer the same prompt.
- **Wrong composition** — check the reference order before regenerating.
- **Wrong identity** — check that the character portrait is second, not first.
- **Wrong style** — add one concrete style sentence, not five adjectives.
- **API error** — read the message; a 4xx is a request problem, not luck.

Every retry costs money. One deliberate retry is normal; five is a prompt bug.
