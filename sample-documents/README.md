<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../docs/assets/death-tech-lockup-endorsed-on-dark.svg">
  <img src="../docs/assets/death-tech-lockup-endorsed-on-light.svg" alt="death.tech, part of octopuslegacy" height="36">
</picture>

`// design engineer interview · sample documents`

# Sample documents

Three files to upload while you build and test.

| File          | Result              |
| ------------- | ------------------- |
| `clear.png`   | Accepted            |
| `blurry.png`  | Rejected as blurry  |
| `expired.png` | Rejected as expired |

The backend never looks inside a file. The file name decides the result. A name
containing `blurry` is rejected as blurry, a name containing `expired` is rejected
as expired, and any other name is accepted. Capitals make no difference. Every
upload shows as processing for a few seconds first.

Use only these files. Never upload a file of your own.

Each file is a plain card that was invented for this exercise. The backend
measures the size of an upload and then discards it. The file is never stored.

The cards were drawn by `backend/scripts/make_sample_documents.py`.
