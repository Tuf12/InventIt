# Contest checklist

Working list for the Meta Muse Ember Hackathon. The full rules stay in [MetaEventDetails.md](../MetaEventDetails.md). Check items off here as they are done.

Submissions are due **December 2, 2026 at 9:00 PM ET**. Judging is December 3–6. Winners are announced December 7. Dates can move, and changes are posted on the event page.

Submit at [the hackathon form](https://cerebralvalley.ai/e/muse-ember-hackathon/hackathon/submit).

## Before building

- [ ] Meta Model API account exists, with a card on file for the refundable holding charge.
- [ ] Hackathon application is approved and the $10 credit is visible on the billing page. Credits arrive in batches around 10 AM and 3 PM ET after approval. Final approvals are by November 30 at 12:00 PM ET.
- [ ] Spend-limit email is set. It only sends mail. It does not appear inside the app. The app shows its own warning from the usage it has already recorded.
- [ ] Confirmed whether Muse Code sessions draw on the same $10. If they do, coding on that account spends the contest budget.
- [ ] Discord is joined for official updates: [hackathon Discord](https://cerebralvalley.ai/e/muse-ember-hackathon/discord).

## While building

- [ ] Every user-facing model call uses `muse-ember-1.0`.
- [ ] Each call is logged: model id, input tokens, cached tokens, output tokens, reasoning tokens.
- [ ] Each response's token counts are priced at Muse Ember's rates and added to a running total. Through December 2, 2026 at 9:00 PM ET the app warns at $8. Calls are not refused on a guess of the next reply. Going over $10 disqualifies the entry. The warning is not a permanent cap on the app.
- [ ] The repository is public.
- [ ] The work is new for this hackathon. Anything older is kept out of the demo.
- [ ] The product is the invention workflow. Invention memory ([invention-memory.md](invention-memory.md)) uses a hybrid local vector + FTS5 store and mid-reasoning `recall_invention` calls inside that workflow. The entry is not a basic retrieval demo, and a rating board is not the main feature.
- [ ] Sources, code, and data used in the project are ones we have the rights to use.

## Submission packet

All of these go in with the form.

- [ ] Public GitHub repository link, and the repo is actually public.
- [ ] Project description.
- [ ] Demo video, at most 3 minutes, and the link works. It shows the working app and the code built during the hackathon, and a judge can tell that work from anything older. The interface has to carry this recording. Judges score whether the video is worth watching. The screen notes are in [screens.md](screens.md).
- [ ] Usage screenshot from the [usage page](https://dev.meta.ai/usage): dates set to November 23–December 2, filtered to Muse Ember, showing total tokens and spend.
- [ ] Prompt and token trace that matches that spend.
- [ ] If Muse Code was used to build: `/export`, Trajectory, and that JSON file attached.

## What judges score

The product is the feature set in the other docs. These scores shape the contest recording and the look of the app, because the recording is how judges see the work. The contest does not require an in-app login. Participation is solo. The Meta account is the API account for the build.

- **Impact (30%).** A person with several inventions can see which one to work on first. Fits the "cheap enough to run on everything" problem: the same checks run across the list on a small budget.
- **Use of Meta AI tooling (25%).** Ember watches the narrated sketch walkthrough, locks the live spec, replays `reasoning.encrypted_content` with mid-reasoning `recall_invention` calls on `/v1/responses`, and runs the multi-step Viability Verdict + skeptical Challenge Pass.
- **Technical depth (20%).** Draw-then-explain `ffmpeg` video trimming, hybrid `sqlite-vec` + `FTS5` per-invention memory, strict isolation, and token-accurate spend tracking are real engineering, not a thin wrapper around one prompt.
- **Demo (25%).** The video shows a real invention go from a sketch + voice walkthrough in `Define & Show` to a candid, sourced `Viability Verdict` and challenged score, and the run holds up live.

One project can be considered for both prizes: Best Frontier Build, and Scale the Real World.
