# Deep Researcher

Ask a hard question, watch the evidence arrive, and get a report where every sentence can be checked.

Press a sentence and you see the exact words of the source behind it. A sentence with weak support, or with no
source at all, is marked. When sources disagree, you see both sides.

It is one program with one file. It runs on your computer, with your own model.

## Start

You need [uv](https://docs.astral.sh/uv/) (it brings Python 3.12 or newer by itself) and git.

```bash
git clone https://github.com/LGuillermoAngaritaG/on_premise_deep_researcher
cd on_premise_deep_researcher
uv run deep-researcher example
```

This opens a complete example run in the browser. It needs no key, no model and no internet. The town, the pages and
the model's answers in it are invented; the reading, the checks and the protection are the real program.

For your own questions:

```bash
uv run deep-researcher
```

No model yet? The first page shows one line to copy. It downloads a free model once: 3.0 GB with llama.cpp, 3.3 GB with
Ollama, about 8 minutes on a 50 megabit line. The page shows how much has arrived, and connects by itself. The model needs about 5 GB of free memory.
With [llama.cpp](https://github.com/ggml-org/llama.cpp) the line is:

```bash
llama-server -hf ggml-org/Qwen3.5-4B-GGUF:Q4_K_M --no-mmproj -np 4 -c 32768
```

Any model server that speaks the OpenAI style works (Ollama, LM Studio, llama.cpp, vLLM, [NVIDIA NIM](nvidia-nim.md)).
If it is on this computer at its usual port, it is found by itself. If not, give the address in Settings.
Add files (PDF, Word, web pages, text) or turn on the web, write the question, press Enter.

The only package is `pypdf`.

## What the signs mean

| Sign | Meaning |
| --- | --- |
| bar on two or three legs | two or more separate sources say it |
| bar on one leg | one source says it |
| bar on crossed legs | sources disagree; both sides are shown |
| bar on a broken leg | weak: something in the sentence is not in the source, or not in the same way |
| broken bar, no legs | the model wrote it without a source |
| bar on the ground | fallen: you tried to prove it wrong, and more sources speak against it than for it |
| a line under the legs | you tried to prove it wrong, and nothing was found against it |

How a sentence is checked:

1. The model never copies a quote. It can only point at line numbers of a saved page, so a quote is always exact.
2. Plain code compares the sentence with the quote: numbers with their size, unit and year, names, "not", opposite words, "may" that became
   "will", "some" that became "all", advice, causes and reasons that the source does not give,
   a comparison told the other way round, and a condition that is left out. It also looks around the quote for words like
   "this is a myth", for a correction on the same page, and for pages that call themselves satire.
3. Plain code counts separate sources. Two sites with the same text, or two that repeat the same third one, count as one.
4. The model looks a second time at the sentence and only the quotes under it. If one of the two has a doubt, the sentence is weak. There is one
   exception: when the model says "partly" but every word is in the source in the same order, the code wins.

A first short answer comes in seconds, from the lines that fit best. The parts follow. At the end a final short answer takes
the place of the first one.

To find disagreements, the program puts lines from different sources side by side when they talk about the same thing with
other numbers, dates or words. The model says if both can be true. The sentence about it is written by the program, from the
exact values of both sides, with the newer source marked when the dates are known.

The checks find many mistakes, not all. They tell you if the source says it, not if the source is right. `exam/truth.py` has 52 small invented
mistakes and what the program makes of them; the numbers are in [PERF.md](PERF.md).

**Try to prove this wrong.** Press a sentence, then this button. The program looks only for sources against it: in the pages of the report and,
with the web on, in new ones. The time it takes is said before. The sentence then holds, becomes disputed, or falls.
When it falls, the words that made it fall are shown first, and one press puts it back. It is then disputed, not proven, and saved files say that
you put it back. With your own files in the
report, the sentence is not sent to a search engine.

## What leaves the computer

- Nothing, when the web is off and the model runs here.
- With the web on: the search words (made from your question) and the page requests. "Look for more proof" and "Try to prove this wrong" also send
  the words of that sentence, but never when the report has files of yours. Each one is listed in the run.
  Text from your files is never used as search words.
- With a model on another computer: your question and the text that is read. The page says so before you start.

## Protection against hostile pages

- Pages cannot start anything. The model has no tools; each page is read alone; the only accepted answer is line numbers.
- Text that a person cannot see is not read: hidden parts of a web page, and white, tiny or invisible text in a PDF. Text that gives orders to a model is cut out, and the source is marked.
- Addresses inside your network are never opened, not even after a redirect. The same for your own public address.
- An address in a sentence is cut down to the name of the site, so a page cannot give you a link that carries your question away.
- A broken page or a broken address stops only itself, not the run.
- Text hidden by an outside style sheet, or by a picture on top of it in a PDF, is not found, and a page can still lie in normal words. That is why the words
  behind each sentence are one press away.

## The web

- A site that refuses robots (its `robots.txt`) is not read. The run says so, next to the name of the site.
- The same for pages behind an account, a cookie wall or a "are you human" check. They are never counted as a source.
- Requests carry a general name, not yours. Few pages are asked from each site.
- Tables, long pages, PDFs and pages in other languages are read. A page that is only pictures is not.

## Other things it does

- **Stops and goes on.** Close it, or kill it, in the middle of a run. It goes on at the next start, from the last finished step. When the
  connection or the model goes away, the run stops with the reason, and "Go on" does the rest.
- **Asks a page once a day.** An older copy is read again for a new report. When the page changed, old reports keep the old words.
- **Look for more proof** on a sentence that has one source or none.
- **Ask one more thing** and the report gets a new part.
- **Save** a report as one web page where pressing a sentence still works, offline, or as Markdown with the quotes as notes.

Keys: `J` `K` next and previous sentence, `N` next sentence to look at, `O` whole page, `/` ask more, `Esc` close.

## Settings

| Option | Meaning |
| --- | --- |
| `--file PATH` | the file that keeps everything (default `~/deep-researcher.db`) |
| `--port N` | default 4870 |
| `--no-open` | do not open the browser |
| `DEEP_RESEARCHER_API_KEY` | key for a model server that wants one; it is not written to the file |

Web search uses DuckDuckGo, or your own SearXNG server if you give its address in Settings.

## Work on the code

```bash
uv run pytest
```

| File | Job |
| --- | --- |
| `engine.py` | the steps of a run, saved one by one |
| `checks.py` | how well a sentence stands |
| `text.py` | pages and files to numbered lines; finds hidden text and orders |
| `web.py`, `model.py` | the only two places that talk to the outside |
| `store.py` | the SQLite file |
| `server.py`, `ui/` | the page |
| `example.py` | the recorded example |

How well it does with a real model is in [PERF.md](PERF.md). `exam/` has the questions with planted traps:
`uv run python exam/run.py 1-pool --address http://localhost:8080/v1 --out results`.

## What the first version had and this one does not

- Google search next to DuckDuckGo. Here it is DuckDuckGo, or your own SearXNG server (which can ask Google).
- Gemini and other cloud models with only a key. Here you give an address in the OpenAI style; Google has one, but it was not tried.
- A talk before the start: the program asked questions back and waited until you accepted the plan. Here it starts at once, and you take parts out
  or ask one more thing while it runs. You cannot write the plan yourself.
- A chat with a long, free text at the end. Here the report has short sentences, each with its source.
- Other tools through MCP servers, and prompts in files that you can change without touching the code.
- An HTTP API (`/sessions`, `/converse`) and use from other computers. Here the program answers only on this computer.
- Docker Compose and PostgreSQL, and the four notebooks. All of it is in git at `0dd5aec`.

## Reports of the first version

The first version (September 2025: FastAPI, Chainlit, a search server and PostgreSQL in Docker) is in git at `0dd5aec`.
Two steps bring its reports here. The first only reads; the Docker volume `postgres_data` stays as it is.

```bash
docker start postgres_db
docker exec postgres_db psql -U myuser -d mydb -AtqX -c "SELECT json_build_object('created', s.created_at, 'question', (SELECT content FROM messages m WHERE m.session_id = s.session_id AND m.role = 'user' ORDER BY m.created_at LIMIT 1), 'report', t.data->'state'->>'report') FROM states t JOIN sessions s USING (session_id) WHERE t.data->'state'->>'report' <> ''" > old-reports.jsonl
uv run deep-researcher import old-reports.jsonl
```

`myuser` and `mydb` are the names from the old `.env`. The old version did not keep the words of its sources, so every old
sentence stands on nothing here. The sources it named are listed under the report.
