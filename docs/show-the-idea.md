# Show the idea

The idea video is the main feature. The invention usually does not exist yet. The app creates the footage of that idea and edits it. Muse Ember watches the edited clip and proposes entries for the live invention spec. Later turns in the same chat can reference what the clip showed.

This is the step that puts Muse Ember in the driving seat. Muse Ember is not the only low-cost model that accepts video. [Gemini 2.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-2.5-flash-lite) matches Ember’s $0.10/M input tier; [Qwen3.7 Flash](https://docs.qwencloud.com/models/qwen3-7-flash) is cheaper still ($0.03/M input) and takes native `video_url`. Benchmarks are uneven across those models—there is little shared measured coverage ([Muse Ember vs Qwen3.7 Flash](https://token.app/compare/muse-ember-vs-qwen3.7-flash))—so the fair claim is workload-specific, not “only Ember can watch MP4.”

What the public numbers support for **this** app:

- **Composite reasoning / agentic work:** Meta reports Ember at about **36** on the [Artificial Analysis Intelligence Index](https://artificialanalysis.ai/articles/meta-s-muse-ember-is-the-cheapest-model-scoring-36-on-the-intelligence-index) (max) and **80.6%** on PerceptionBench with tools. Flash-Lite sits near **10** on the same intelligence index in third-party runs ([comparison](https://llm-stats.com/models/compare/gemini-2.5-flash-lite-vs-muse-ember-1.0)). Qwen3.7 Flash has **no measured** AA Index in common mirrors as of late 2026; **GDP.pdf** is about **11.6%** estimated for Qwen versus **22.8%** measured for Ember ([leaderboard](https://benchgap.net/b/aa-gdp-pdf/current)).
- **Video-centric agent benchmarks:** Qwen3.7 Flash scores **55.0%** average on [AgentVQA](https://arxiv.org/abs/2610.31494) with native video (**72.5%** on Egocentric Videos)—a real strength for “what happens in this clip” Q&A. InventIt still needs structured spec output, narration, and later recall-heavy turns, not only clip labeling.
- **Narration on the clip:** The inventor records a spoken walkthrough over their finished sketch views. Ember documents **audio + video** on one model. Qwen’s docs steer **sound inside video** to [qwen3.8-omni-flash](https://docs.qwencloud.com/developer-guides/getting-started/text-generation-models), not `qwen3.7-flash` alone.

Haiku 5.5 and GPT-6 Luna at Ember’s price band still take text and images only—no native video. The contest build stays on `muse-ember-1.0` because it fits the hackathon, reads pictures and soundtrack together, and leads the composite scores this workflow depends on—not because video-in is exclusive to Ember.

There is no footage-generation service and no video API key. The app makes the clip itself.

## What the video is

The video presents the invention to Muse Ember inside `Define & Show`: what it is, what each part does, what moves in what order, and what it is not. Recording *while* trying to draw leads to slow, hesitant videos full of half-drawn shapes and erasures. Instead, **the inventor draws first with no clock running, then records a tight spoken walkthrough over the finished drawings**—or uploads a video they already made. The clip stays on this invention.

## How the footage is made

Two ways in:

- **Draw first, then record the walkthrough.**
  1. **Draw at your own pace (mic off).** The canvas provides optional patent-style view slots—`Perspective`, `Front`, `Side`, `Top`, and `How it moves`—with pen, line, arrow, and eraser tools. Even a single view is enough; unused views stay empty without needing to click through a wizard. The inventor sketches, erases, and refines with zero time pressure.
  2. **Present and explain (mic + canvas capture on).** Once the sketch is ready, the inventor clicks **Record explanation**. A timer starts, and the inventor steps through their drawn views using a pointer / highlight / motion-arrow overlay while explaining clearly what Ember is looking at and how it operates. Stop previews the recorded walkthrough; the inventor can replay it, re-record the explanation (without losing their underlying drawings), or send it.
- **Upload.** An MP4 they already made, or another video file `ffmpeg` can convert to MP4 (a phone filming a paper sketch or physical mockup, or an external screen recording). The app runs that file through the same edit and preview.

Ember watches one compact MP4. The sheet and the spoken walkthrough show how the mechanism works. The app does not rebuild the views into a 3D solid. One clip belongs to one invention.

## Editing the clip

`ffmpeg` edits the presentation before Ember watches it. Ember bills input tokens, not file size, so the edits that matter reduce redundant frames and dead air while keeping every visual callout and spoken word:

- Leading, trailing, and mid-take silence comes out.
- Stretches where neither the view, pointer/callout, nor voice changes are trimmed.
- The picture is scaled down to sketch-readable resolution.
- The frame rate drops to the moments the view or pointer/annotation actually changes.
- The voice stays intact, because the spoken explanation carries the physics, purpose, and boundaries of the invention.

Because drawing happened *before* recording started, every frame Ember sees already shows a complete, legible diagram rather than a half-finished line. Browser recordings and uploaded videos in other formats convert to MP4 before the edit.

## The Ember watch

The edited MP4 is counted with `POST /v1/responses/input_tokens` before it is sent. That count is the real input budget. If the clip plus the prompt would cross the 200K input-token line (where long-context pricing kicks in), the app trims further or asks for a tighter walkthrough before sending.

The MP4 is sent on this invention's chat at low reasoning effort. Ember replies in the thread and proposes updates directly on the live **Invention Spec** (`Concept & mechanism`, `How it differs / Not this`, and `Key constraints`). Accepting those takeaways confirms them in the spec and writes `video_grounding` kinematic anchors into [invention-memory.md](invention-memory.md) so later text-only research turns keep the geometry without re-sending the video. Sending a new take retires still-pending proposals from the previous take while leaving already-confirmed spec entries untouched until the inventor accepts a replacement.
