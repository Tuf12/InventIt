
Muse Ember
Muse Ember is the efficient execution model in the Muse family, built for high-volume, repeated work. It runs the sub-agent tasks, tool calls, and routing inside larger agent workflows, and processes large collections of images, files, and records. Pair it with Muse Spark or Muse Wonder: the larger model plans, and Muse Ember handles the volume.

At a glance
Standard mode
 model ID	muse-ember-1.0
Input	Text, image, video, audio, and PDF
Output	Text
Context window	1,048,576 tokens
Max output	524,288 tokens
Reasoning effort
"minimal" to "max"; the default is "max"
Endpoints	
Responses
, 
Chat Completions
, 
Messages
Pricing	Pay-as-you-go, with long-context rates for requests over 200K input tokens; see 
Muse Ember pricing
Rate limits	See 
rate limits
Build with Muse Ember
Use Muse Ember for bounded work that repeats many times:

Sub-agent tasks: run the focused coding tasks, terminal commands, and lookups that a main agent hands out.
Tool calls: drive tool calls inside a larger workflow, where cost and latency per call add up.
Routing: classify requests and send each one to the right handler or model.
Work across large collections: run the same task over thousands of images, files, or records, such as captioning and sorting photos, extracting fields, or classifying tickets, with many Muse Ember requests running in parallel.
Muse Ember accepts the same request body as Muse Spark, so switching most examples is a model ID change. 
Switch between models
 lists what differs. It works with 
computer use
, 
image understanding
, 
tool calling
, 
structured output
, and 
search grounding
.

For hard single-shot coding problems, knowledge-heavy questions, or visual coding, use Muse Spark or Muse Wonder. See 
Choose a model
.

Pair Muse Ember with a larger model
In an agent, run Muse Wonder or Muse Spark on the main loop to plan and reason, and hand repeated subtasks to Muse Ember. The reasoning models accept the same request body, so each request picks its model with the model field. 
Combine models in one agent
 shows how to set this up in the harnesses you already use.

Make your first call
Send a request to the 
Responses API
 with your MODEL_API_KEY:

shell

curl -X POST "https://api.meta.ai/v1/responses" \
  -H "Authorization: Bearer $MODEL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
  "model": "muse-ember-1.0",
  "input": "Classify this support ticket as billing, bug, or feature request, and give a one-sentence reason: \"I was charged twice for my October invoice.\""
}'
For the same call in Python or TypeScript, follow the 
quickstart
 and set the model to muse-ember-1.0.

Availability
Muse Ember is on Model API and in 
Muse Code
, on pay-as-you-go and with any subscription.

Model	Model API (pay-as-you-go)	Muse Code
Muse Ember (muse-ember-1.0)	Standard mode	Pay-as-you-go and 
every plan
On Model API, Muse Ember runs in 
Standard mode
 only; it has no Contributor-mode variant. A request with more than 200K input tokens, such as one with a long conversation history, is billed at higher long-context rates. See 
Muse Ember pricing
 for both tiers. On a Muse Code subscription, a request with more than 200K input tokens uses your plan's usage faster.

## Low-cost video-in models (InventIt)

InventIt’s idea video sends an edited MP4 with spoken walkthrough narration. That step needs a model that accepts video and still reasons well enough to propose live spec entries without collapsing the invention into a lookalike.

| Model | Native video in | Typical input price (≤200K) | Benchmark notes relevant to InventIt |
| --- | --- | --- | --- |
| **Muse Ember** (`muse-ember-1.0`) | Yes | $0.10 / Mtok | Meta: ~**36** [Artificial Analysis Intelligence Index](https://artificialanalysis.ai/articles/meta-s-muse-ember-is-the-cheapest-model-scoring-36-on-the-intelligence-index) (max); **80.6%** PerceptionBench (with tools, Meta-reported). |
| **Qwen3.7 Flash** | Yes ([QwenCloud](https://docs.qwencloud.com/models/qwen3-7-flash)) | **$0.03** / Mtok input | Cheapest native video-in row here ([token.app pricing](https://token.app/compare/muse-ember-vs-qwen3.7-flash)). **No measured** [Artificial Analysis Intelligence Index](https://openrouter.ai/compare/moonshotai/kimi-k3/qwen/qwen3.7-flash) for Flash as of public mirrors. Strong on **agentic video** Q&A: **55.0%** avg / **72.5%** Egocentric Videos on [AgentVQA](https://arxiv.org/abs/2610.31494) (native `video_url`). **GDP.pdf** ~**11.6%** estimated vs Ember **22.8%** measured ([benchgap](https://benchgap.net/b/aa-gdp-pdf/current)). For **sound inside the clip**, Qwen steers to [qwen3.8-omni-flash](https://docs.qwencloud.com/developer-guides/getting-started/text-generation-models); Ember reads **audio + video** on `muse-ember-1.0`. |
| **Gemini 2.5 Flash-Lite** | Yes ([Google model card](https://aistudio.google.com/docs/models/gemini-2.5-flash-lite)) | $0.10 / Mtok | Third-party runs often ~**10** on the same Intelligence Index; multimodal index scores trail Ember in side-by-side aggregators ([llm-stats](https://llm-stats.com/models/compare/gemini-2.5-flash-lite-vs-muse-ember-1.0), [docsbot](https://docsbot.ai/models/compare/gemini-2.5-flash-lite/muse-ember)). |
| **Claude Haiku 5.5** | No (text + images) | From $0.10 / Mtok | [Model overview](https://platform.claude.com/docs/en/models/haiku-5-5/overview): text and images → text. |
| **GPT-6 Luna** | No (text + image) | From $0.10 / Mtok tier | [OpenAI model card](https://developers.openai.com/api/docs/models/gpt-6-luna): text and image inputs; `v1/videos` not supported. |

Ember is **not** the only low-cost video-in model (Qwen3.7 Flash and Flash-Lite are real alternatives). There is also **no** apples-to-apples video-only shootout that covers every row; [token.app](https://token.app/compare/muse-ember-vs-qwen3.7-flash) explicitly refuses a quality verdict because shared measured benchmarks are thin.

For InventIt’s workload—**narrated** sketch walkthrough video, structured spec proposals, recall-heavy agent turns on the Meta Responses API—the scores that align best still favor Ember: measured **~36** AA Intelligence Index, **80.6%** PerceptionBench (Meta), and **22.8%** GDP.pdf versus Qwen’s missing AA Index and lower GDP.pdf estimate. Qwen3.7 Flash is worth citing in a contest Q&A: it is **cheaper** and can lead on **AgentVQA**-style video understanding, but that is not the same as holding invention identity across reasoning-heavy downstream steps. Swapping off Ember keeps video in the pipeline; it weakens perception, narration, and agentic reasoning where the app fights training-set drift.

Next steps
Weighing Muse Ember against Muse Spark and Muse Wonder? 
Choose a model
 compares them workload by workload.
Get schema-guaranteed JSON from routing and extraction steps with 
structured output
.