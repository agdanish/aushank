# First replies of the real Patram, by hand

About 18 minutes of clicking. It gives Patram's own replies on 15 invented bills. A script scores the batch numbers against the printed ones.

It does not replace the API or the weights. The Playground shows no token probabilities. Nobody can check which version of the weights answers. The app's strips and spelling do not happen. So these numbers are never the numbers of the report.

## Rules

- Upload only the pictures in `data/sample/playground/pages/`. They are invented. Never a real bill. The Playground's terms let BharatGen use uploads for training, for good (https://bharatgen.com/terms-of-service/, section 6).
- You do every click yourself. No bot, no extension, no agent (same page, 8.3).
- One account for one person (2.2). Accepting the terms is your decision. You must be 18 or older.

## Steps

1. Open https://playground.bharatgen.com/vision and sign in. (3 minutes)
2. Open a plain chat, not a workflow template. We have not seen the inside, which needs a sign-in. If there is a choice of models, take Patram 1.5.
3. For each picture, `kit-01.jpg` to `kit-15.jpg`: (1 minute each)
   - start a **new** chat,
   - attach the picture,
   - paste the request below, unchanged (also in `data/sample/playground/prompt.txt`), and send,
   - copy the whole reply and paste it into `data/sample/playground/replies.txt` under `=== kit-01 ===` (and so on).
4. Keep the first reply, also when it is bad. Do not ask again, do not correct it. If there is no reply at all, leave the line empty.
5. You may stop at any point. Five bills are already useful.
6. Optional, 5 more minutes: `kit-01` to `kit-05` again, each in a new chat, with the request in `data/sample/playground/prompt_unclear.txt`. Paste under `=== kit-01 unclear ===`.
7. Send back `replies.txt` (attach it in the Claude chat, or commit it) and say the day you asked, and the credits used if the page shows them.

## The request

```
This is a purchase bill from a medicine distributor to a medicine shop. Read the table of medicines. Reply with JSON only: an object with the key lines, a list with one object per row, each with the keys sno (the serial number printed at the start of the row), product (the medicine name as printed), batch (the batch number: copy every letter and digit exactly, one by one), expiry (the expiry month and year as printed), qty (the billed quantity as printed, without the free quantity), amount (the last amount printed on the row, at the right-hand edge). One object per printed row, in order from top to bottom. Never skip a row and never repeat one. Do not read total rows. Reply with JSON only. Use null for anything that is not on the page.
```

## Then

```
python scripts/playground.py score --date 2026-12-26
```

It writes `results/playground/recordings.jsonl` (every reply as pasted) and `results/playground/summary.json`. It reports batch numbers that are exact, one character off, otherwise wrong or missing, the same for plain OCR on the same pictures, and what the matching rule does with the 10 listed batches on these bills.
