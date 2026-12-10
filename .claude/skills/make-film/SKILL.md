---
name: make-film
description: Make a Terra Cantata travel film from a folder of photos taken in the Alps - preflight, photo intake with your own place and sky recognition, review with the person, geography, the multi-hour render and verification. Use when someone asks to turn their photos into a film, add a trip, or resume or check a film build.
---

Follow `docs/agent-runbook.md` in this repository exactly, step by step; read it in full before starting. Answer recognition requests as `docs/agent-recognition.md` specifies, by looking at each preview image yourself.

Before you start, make sure of three things with the person:

1. Where the photos are (a folder path).
2. Whether you may show previews of the photos to your model (`--recognizer-consent`). Without consent, use `--recognizer none`.
3. That they will review the stops, dates and weather before the render, which takes hours.

Never commit or upload photos, previews, `.local/` or `artifacts/`.
