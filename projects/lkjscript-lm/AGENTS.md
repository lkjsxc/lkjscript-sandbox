# lkjscript-lm

Read README.md first (it states what is measured vs only implemented vs planned) and the root AGENTS.md and CONTRIBUTING.md.

- Toolchain: lkjscript generation two at the pinned commit in `scripts/lib.sh`, cloned into the ignored `.toolchain/`. Do not edit or vendor the compiler; report language gaps in `docs/language-findings.md`.
- Tasks: `./sandbox lkjscript-lm setup|build|check|test|run`. Reject unknown tasks.
- Heavy runs (training, `run`) must use `nice -n 19`, at most 4 threads/processes, and `crew job run` with a timeout when under crew. Never run the full study in a foreground shell.
- Never commit `.toolchain/`, `.venv/`, `.cache/`, `target/`, `data/`, `checkpoints/`, `artifacts/`, `.work/`, checkpoints, usage logs, session transcripts, tokens, or local paths. The Mistral helper scripts log to the ignored `.cache/` by default.
- Keep claims honest: state numbers only with the commit/seed/step count they were measured on; round-one numbers do not describe current sources; `ARTIFACTS.sha256` holds round-one hashes. Update both files and the Status table when results change.
- Keep `LICENSE` and `NOTICE` and `DATA_MANIFEST.json` provenance. Do not reference the retired standalone lkjscript-lm GitHub repository; its history lives here.
- Next work (planned): `docs/guides/NAME.md` before delegating any task to a model, `docs/survey.md` of methods beyond e-means, then the multi-seed round-two study and a round-two section in the docs.
