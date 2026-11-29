# HiParis2026

SubtitlesForTruth is a static concept website for a live-speech fact-checking product. It is built with plain HTML, CSS, and JavaScript and can be hosted on GitHub Pages.

## Publish on GitHub Pages

1. In the repository's **Settings → Pages**, set the build and deployment source to **GitHub Actions**.
2. Push to `main`, or run **Deploy static site to GitHub Pages** from the **Actions** tab.
3. Once the workflow completes, GitHub Pages displays the published URL in the deployment details and **Settings → Pages**.

## Run locally

Serve the folder over HTTP (YouTube embeds don't play from `file://`):

```
python -m http.server 8000
```

Then open http://localhost:8000.

The demo embeds ABC News' "President Trump's election night remarks" and syncs scripted fact-check cards to it. Clip timing is set in the `CLIP` / `LINES` config at the top of `script.js`. The site is a concept prototype: the corrections cite real sources, but it does not perform live transcription or web research.

## Prediction models (Hi!ckathon #7 leaderboard)

| Target | Code | Leaderboard (CCC) |
|---|---|---|
| Valence | `valence/valence_model.ipynb`: lexical pseudo-label distilled into a TF-IDF ridge | 0.47 |
| Arousal | `arousal/emotion_pipeline_v4.py`: heuristic teacher, distillation and speech registers | 0.62 |

See each folder for usage, including the 10,000-row live mode.
