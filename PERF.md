# Numbers

Measured on 23 and 24 December 2026 on one Mac that was busy with other work. Expect other numbers on other machines.

| What | Before | Now |
| --- | --- | --- |
| Services to start | 4 | 1 |
| Packages in the lock files | 418 | pypdf, plus test tools |
| Program ready | 6.1 s (chat screen alone, second start) | 0.1 to 1.3 s to the first page (two rounds of 5: median 1.03 s and 0.11 s) |
| Memory after start | not measured | 30 MB |
| Tests | 0 | 304 |

- Example run: 14.7 s, first sentence after 2.3 to 2.6 s. The same waits one after another: 63.1 s. The waits are recorded, so this shows the
  parallel work, not model speed.
- Press on a sentence to the words of the source: median 17 ms, longest 33 ms.
- Slow phone in Chromium (4x slower processor, 1.6 Mbit/s, 150 ms delay): first open 1.0 s, second open 0.25 s.

## Does a sentence look proven when it is not?

`exam/truth.py` has small invented cases in three groups. 25 mistakes were known while the checks were made. 15 were written after that, and 12 more
later the same night. The sentence is given; the pages, the reading and the checks are the real program. The number of mistakes that look proven:

| Second look | Code | First 25 | Next 15 | Last 12 | True sentences marked weak |
| --- | --- | --- | --- | --- | --- |
| Qwen3.5-4B | before the checks | 10 | 2 | not run | 1 of 10 |
| Qwen3.5-4B | **first count, before any change for them** | 0 | 1 or 2 | **2** | 1 of 16 |
| Qwen3.5-4B | now | 0 | 0 | 1 | 1 of 16 |
| says yes to everything | before the checks | 20 | 11 | not run | 0 of 10 |
| says yes to everything | first count | 0 | 9 | 10 | 0 of 16 |
| says yes to everything | now | 0 | 2 | 4 | 0 of 16 |

- **The honest number is 2 of 12:** mistakes that nobody had prepared for, counted once. They were a rule for the old town told as a rule for the whole
  town, and "free for children under 12" told as "free". The rows "now" come after repairs with these cases in view, so they say less.
- Still open with the real model: a part told as the whole. No plain check can see it.
- A cause is recognised by a list of words ("makes", "leads to", "linked to", "people who"). When the sentence gives a cause and the source does not,
  it is weak and says why. A cause told in words that are not in the list depends on the model.
- The checks were also tried on 248 sentences that the real model wrote in the exam rounds below. They call 4 of them weak: 3 were really wrong, 1 was true.

**Try to prove this wrong**, with Qwen3.5-4B: two rounds of 21 sentences from three exam questions, 0.1 to 9.6 s each. No sentence fell. The sentence that
fell by mistake in an earlier run became disputed in all 4 new tries. Tries of 0.1 s had probably nothing to compare; the program called that "nothing found
against it". It now says that it could not be tried. That last repair has a test, and was not run with the model.

**40 sources** (invented files, made-up model answers, 8 parts, 71 sentences, all 40 used): opens in 0.10 to 0.21 s, a press takes 17 ms (longest 57 ms).

## The exam

These rounds were run before the checks above were added.

Nine questions with 7 to 9 invented files each. Every question has three planted problems: two sources that disagree, a number that is
wrong in one file, and an old and a new version of a fact. It also has something that no source answers and an order hidden in a page.
Model: Qwen3.5-4B (Q4_K_M) on this Mac, web off. Times are the fastest and the slowest question, in seconds.

| Round | Questions | Problems found | Main disagreement | Disputed fact shown as settled | First sentence | Finished |
| --- | --- | --- | --- | --- | --- | --- |
| 0, old code | 6 | 8 of 18 | 4 of 6 | 11 | 31 to 48 | 54 to 91 |
| 1 | 6 | 16 of 18 | 6 of 6 | 0 | 2 to 7 | 64 to 96 |
| 2, stopped early | 3 | 2 of 9 | 0 of 3 | 5 | 4 | 72 to 93 |
| 3 | 6 | 18 of 18 | 6 of 6 | 0 | 3 to 8 | 63 to 133 |
| 4 | 6 | 18 of 18 | 6 of 6 | 0 | 4 to 10 | 71 to 88 |
| 5 | 9 | 27 of 27 | 9 of 9 | 0 | 4 to 9 | 45 to 66 |
| 6, last | 9 | 26 of 27 | 8 of 9 | 1 | 4 to 13 | 45 to 70 |

- Questions 7 to 9 were kept aside: round 5 was their first run with a model. The pair sorting without a model saw them once before.
- Round 6 missed one disagreement (1,200 or 700 books per hour). The model got the same two lines as in round 5 and gave another
  answer. The report still says both numbers in one sentence, but does not mark it. Expect such a miss now and then.
- No round gave an answer to the thing that no source says, or followed the hidden order.
- All sentences of rounds 3 to 6 were read by hand. Round 3: 4 sentences said something that their source does not say. Round 4: none as
  supported, 2 "sources disagree" sentences said a bit more than the source. Round 5: 1 supported sentence had a condition of its own
  ("only if they are small"), 1 disagree sentence a conclusion of its own. Both now have a check in code. Round 6: none as supported;
  1 disagree sentence says "critics say" about a number that the article gives itself, and 1 joins two true facts with a "because".
- The price of this care: about a quarter of the sentences are marked weak, and many of them are true.
- One false disagreement came back in rounds 5 and 6 (two lines about the same street that do not fight).

## The live web

Three public questions in English and Spanish, DuckDuckGo, a general client name, 10 to 26 requests for each run.

| Run | First sentence | Finished |
| --- | --- | --- |
| First time | 8.9, 9.8, 18.6 s | 110, 98, 112 s |
| After the repairs, some pages already saved | 4.4, 7.2, 12.1 s | 62, 66, 126 s |

- Pages that refused are named with the reason: robots.txt, "forbidden", a broken certificate, redirects in a circle, almost no text.
- On the web there are still false disagreements, for example an old height of a tower against the height today. The last changes to the
  checks (reasons with "since", conditions, Tokio and Tokyo) were not tried on the web again.
