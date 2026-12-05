# Mascot

A cute screw with big eyes, plain SVG and CSS, no library. One pose is shown at a time beside the chat (`Mascot.tsx`); all poses run live on `/team/mascot`.

| File | What |
| --- | --- |
| `base.tsx` | shared parts: screw body, eyes, mouths, arms, paper, mini screw, `Pose` type |
| `poses/<category>/NN-name.tsx` | one file per pose |
| `poses.ts` | list of all poses in gallery order |
| `mascot.css` | all styles, one section per pose in the same order, host placement at the end |
| `index.tsx` | `MascotArt`, categories, `chatMood()` (chat state to pose) |
| `cue.ts` | `mascotCue(id, ms, variant)`: short one-off poses from anywhere in the app |
| `Mascot.tsx` | host in the chat page: mood, cues, wake on tab focus, yawn after 90 s |

Setting: env `MASCOT=off|left|right` (default `right`) and `MASCOT_SIZE=s|m|l` (default `l`, factor 0.6, 0.8, 1) on the web container, served at runtime by `app/mascot-config.js/route.ts`, which sets `data-mascot` and `data-mascot-size` on `<html>` before the first paint. With `off` nothing is rendered and no space is reserved. Wide screens (1200 px and up): 192 px tall beside the chat card, bottom aligned, outside the card. Narrower: 90 px tall above the composer, faded out while the thread is scrolled up so it never covers text. Below 360 px: hidden. `prefers-reduced-motion`: static pose, the entrance only fades in. On first appearance it plays the spawn pose, then waves. The chat starts empty on every visit; a conversation left in the session moves to the list of past conversations. The host is a button (aria-label "TorqueStripe mascot"); the drawing itself is `aria-hidden`.

## Idle

| # | Pose | Trigger | In the app | File |
| --- | --- | --- | --- | --- |
| 1 | Ready | Default rest pose: after the wave, after an answer, whenever nothing else is going on. | yes | `poses/idle/01-idle.tsx` |
| 2 | Waving hello | Empty chat on page load, then idle. | yes | `poses/idle/02-wave.tsx` |
| 3 | Reading along | The user types in the composer: eyes follow the text, head nods. | yes | `poses/idle/03-typing.tsx` |
| 4 | Long idle | No interaction for 90 s on the chat page: yawns and stretches one arm. | yes | `poses/idle/04-yawn.tsx` |
| 5 | Waking up | The tab becomes visible again after at least 30 s in the background. | yes | `poses/idle/05-wake.tsx` |
| 6 | Points at the input | An example question is picked: points at the composer for a moment. | yes | `poses/idle/06-point.tsx` |
| 41 | Spawn | First appearance on the chat page: screws itself up out of the floor with a spin and dust, the yellow stripe flashes, then it waves. Reduced motion: fades in. | yes | `poses/idle/41-spawn.tsx` |

## Loading

| # | Pose | Trigger | In the app | File |
| --- | --- | --- | --- | --- |
| 7 | Thinking | Loading, stage “understand”: reads the question, before the search starts. | yes | `poses/loading/07-thinking.tsx` |
| 8 | Screwing in | Loading, stages “translate” and “retrieve”: searches the documents. | yes | `poses/loading/08-screwing.tsx` |
| 9 | Checking the source | Loading, stages “answer”, “check”, “verify”: candidate passages found and being checked. | yes | `poses/loading/09-searching.tsx` |
| 10 | Taking longer | Loading for more than 8 s: dozes off until the answer arrives. | yes | `poses/loading/10-sleepy.tsx` |
| 11 | Reading the datasheet | Loading, stage “rerank”: leafs through the best candidate pages. | yes | `poses/loading/11-reading.tsx` |
| 12 | Measuring | Loading a dimension question (mm, length, diameter, Länge …), instead of screwing in. | yes | `poses/loading/12-measuring.tsx` |
| 13 | Comparing two products | Loading a comparison question (vs, compare, difference, Unterschied …), instead of screwing in. | yes | `poses/loading/13-comparing.tsx` |

## Outcome

| # | Pose | Trigger | In the app | File |
| --- | --- | --- | --- | --- |
| 14 | Found it | Answer with sources: hops, the yellow torque stripe is painted over the head, then idle. | yes | `poses/outcome/14-found.tsx` |
| 15 | Not in the documents | No answer (not in the documents, out of scope): tilts the head, a question mark appears. | yes | `poses/outcome/15-confused.tsx` |
| 16 | Asks back | Clarifying question pending: holds up a question card and taps its foot. | yes | `poses/outcome/16-clarify.tsx` |
| 17 | Sources disagree | Answer with evidence level conflicting: looks back and forth between two sheets. | yes | `poses/outcome/17-conflicting.tsx` |
| 18 | Speaks five languages | No answer because the language is not supported: speech bubble cycles Hoi, Bonjour, Ciao, Allegra, Hello. | yes | `poses/outcome/18-multilingual.tsx` |
| 19 | Engineer on call | Ask an engineer is suggested, the engineer dialog opens or a message is prepared: hard hat on, salutes. | yes | `poses/outcome/19-helmet.tsx` |
| 20 | Engineer replied | A simulated engineer reply arrives: an envelope flies in, happy hop. | yes | `poses/outcome/20-reply.tsx` |
| 21 | Oops | Network or language model error: sweat drop, scratches its head, apologetic. | yes | `poses/outcome/21-oops.tsx` |
| 22 | Rate limit | Too many requests (HTTP 429): watches an hourglass run down. | yes | `poses/outcome/22-hourglass.tsx` |

## Feedback

| # | Pose | Trigger | In the app | File |
| --- | --- | --- | --- | --- |
| 23 | Thumbs up | Positive feedback on an answer: thumbs up back. | yes | `poses/feedback/23-thumbs-up.tsx` |
| 24 | Sad but brave | Negative feedback on an answer: droops for a moment, then perks up with a small fist. | yes | `poses/feedback/24-sad-brave.tsx` |

## Project

| # | Pose | Trigger | In the app | File |
| --- | --- | --- | --- | --- |
| 25 | Writes a note | A project note is saved: scribbles on a small notepad. | yes | `poses/project/25-writing.tsx` |
| 26 | Brings the blueprint | Another project is selected: walks in carrying a small blueprint. | yes | `poses/project/26-blueprint.tsx` |
| 27 | Name badge | Signed in as a demo user: pins on a name badge. | yes | `poses/project/27-badge.tsx` |
| 28 | Sweeps for a new chat | New chat: sweeps the old conversation away with a broom. | yes | `poses/project/28-broom.tsx` |

## Documents and system

| # | Pose | Trigger | In the app | File |
| --- | --- | --- | --- | --- |
| 29 | Shows the passage | Source viewer opened: points at the yellow highlight. | yes | `poses/system/29-viewer.tsx` |
| 30 | Carries the upload | Document upload, progress bar fills (gallery only: the mascot is shown on the chat page). | no, gallery only | `poses/system/30-upload.tsx` |
| 31 | Sorts the sheets | Ingest running: sorts sheets into folders (gallery only: no live ingest status in the chat). | no, gallery only | `poses/system/31-ingest.tsx` |
| 32 | Batch march | Batch mode: a row of small screws marches through (gallery only: the batch page has its own progress). | no, gallery only | `poses/system/32-batch.tsx` |
| 33 | 3D spin | A 3D model is opened from an answer: spins once around its axis. | yes | `poses/system/33-spin.tsx` |
| 34 | Language hat | Interface language switched: puts on the matching hat (EN bowler, DE alpine hat, FR beret, IT boater, RM wool cap). | yes | `poses/system/34-hat.tsx` |
| 35 | Night cap | Dark mode switched on: night cap, moon and stars. | yes | `poses/system/35-night.tsx` |

## Click

Clicking the mascot (or Enter/Space on it, it is a button labelled "TorqueStripe mascot") plays one of these at random, never the same twice in a row, for 2.2 s, then returns to the current mood. Only the mascot's own box takes clicks.

| # | Pose | Trigger | In the app | File |
| --- | --- | --- | --- | --- |
| 36 | Tickled | Click on the mascot (random): giggles and spins once. | yes | `poses/click/36-giggle.tsx` |
| 37 | Big jump | Click on the mascot (random): big jump, a little star pops at the top. | yes | `poses/click/37-jump.tsx` |
| 38 | Wink | Click on the mascot (random): winks and gives a thumbs up. | yes | `poses/click/38-wink.tsx` |
| 39 | Screws down, pops up | Click on the mascot (random): screws itself into the ground and pops back up. | yes | `poses/click/39-pop.tsx` |
| 40 | Tips the hard hat | Click on the mascot (random): lifts its hard hat and bows. | yes | `poses/click/40-bow.tsx` |
