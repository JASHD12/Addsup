# Serving the study model on a free GPU (Study 3)

This page explains how Study 3 is measured. It holds no result. Results appear on the
site and in `docs/REPORT.md`, each with the record under `study/records/` it comes from
(rule 4). The registration is `study/prereg/study3.md`; nothing below changes it.

## What is served

The model is the one Study 1 uses, at the revision Study 1 pins. It runs on Kaggle's
free T4 card through the workflows of T007. A T4 is a 2018 card with no bfloat16 and no
FP8, so vLLM runs it with `--dtype half`. **Every result describes this card.** One
optional run on a newer card may follow, but only inside credits the owner already has
(H16).

Two engines serve the model:

- **vLLM**: `vllm.entrypoints.openai.api_server` with the Hermes tool parser and seed 0.
  The version is printed in every run's `result.json`.
- **llama.cpp**: `llama-server` built from release tag `b13559` with CUDA, loading GGUF
  files.

Both engines expose the same OpenAI chat completions endpoint.

## The workload (T601)

`scripts/serving.py record` runs the analyst (arms V1 and V6) on development companies.
It records every request exactly as the arms send it: messages, tools, temperature,
token limit and output constraint. Study companies are refused (rule 11).

The recording is replayed in three shapes (`src/addsup/serving/replay.py`):

| Shape | Order | Arrival |
|---|---|---|
| repeated | the requests of one company, back to back | steady rate |
| mixed | all companies, round robin | steady rate |
| burst | the mixed order | all at once |

Requests also fall into three prompt lengths for the capacity comparison: short (under
4,000 characters), medium (under 12,000) and long.

## The wrapper (T602)

`src/addsup/serving/wrapper.py` sits in front of either engine:

```bash
ADDSUP_UPSTREAM=http://127.0.0.1:8000 ADDSUP_MAX_ACTIVE=8 ADDSUP_MAX_WAITING=32 \
  uvicorn addsup.serving.wrapper:app --port 8100
```

It does four things. `tests/test_serving_wrapper.py` tests each one against a fake
server:

- **Bounded queue.** It runs at most `max_active` requests at once, with at most
  `max_waiting` waiting. When both are full, it answers at once with
  `503 {"error": {"type": "overloaded", ...}}` and `Retry-After: 5`.
- **Deadlines.** A request that has not finished within its deadline gets `504`.
  If streaming has already started, the stream ends with an error event.
- **Cancellation reaches the server.** If the client disconnects, or the deadline
  passes, the upstream stream is closed, so the engine stops generating.
- **Restart.** `Supervisor` checks `/health` and restarts the engine after a set
  number of failed checks.

`/stats` reports counts of accepted, rejected (overload), deadline, cancelled, completed,
active and waiting requests.

## The measures (T603 to T606)

`src/addsup/serving/bench.py` has two kinds of run.

**Replay** streams the recorded requests to the endpoint at a set concurrency, sending
each at its recorded arrival time. For each request it records:

- the time to the first content or tool-call chunk;
- the gaps between later chunks;
- tokens from the engine's usage report (or the chunk count, when the engine sends no
  usage);
- the output, assembled from the streamed chunks.

An output is **invalid** when:

- a tool call names a tool that was not offered;
- a tool call's arguments are not a JSON object;
- an answer step does not parse.

Timeouts and overload answers are counted separately.

**End to end** runs whole questions through an arm against the served model and scores
each answer with the checker. A **good answer** meets three conditions:

- it finished;
- it came within the deadline;
- it has no contradicted number.

This run also records the **exact-copy share**: the share of stated figures that equal,
at their stated scale, a number in a tool result the model was shown. For example,
21.45 billion copies 21,450,000,000, but 21.5 billion (rounded) does not.

Each summary gives:

- time to first token and time between tokens, at the median, 95th and 99th percentile
  (nearest rank);
- tokens per second;
- GPU memory from `nvidia-smi`;
- invalid outputs and timeouts;
- good answers per hour;
- **cost per 1,000 good answers** = hourly price ÷ good answers per hour × 1,000.

The hourly price is a public list price for the card. It is passed with
`--hourly-price`, and its source with `--price-source`; both go into the record. The runs
themselves use free hours (rule 7), so the cost is what the same work would cost at that
price, not money spent.

## The comparisons

Each comparison is one GPU task, `python gpu/run.py serving --comparison <name>`. Its plan
is `serving_plan` in `gpu/run.py`, and `tests/test_gpu_path.py` tests it without a GPU.

| Comparison | Server settings | Measured with | Hypothesis (from the registration) |
|---|---|---|---|
| precision (T603) | vLLM 16-bit, vLLM 4-bit AWQ, llama.cpp GGUF 8, 5 and 4-bit | end to end on V1 (contradicted share, exact copies, valid tool calls) and a mixed replay | 4-bit raises the contradicted share by less than 2 points against 16-bit |
| capacity (T604) | vLLM 16-bit | replay at 1, 2, 4, 8, 16 and 32 parallel requests, three prompt lengths | good answers per hour rise to a knee and fall after it; the knee is reported |
| prefix (T605) | vLLM with prefix caching on, then off | repeated and mixed replays | caching lowers time to first token for repeated and changes nothing for mixed |
| constrained (T605) | vLLM 16-bit | V6's write steps with no constraint, with V6's JSON schema, and with V6's grammar | constraints remove invalid answers, at a cost in tokens per second that is reported |
| engines (T606) | vLLM 16-bit against llama.cpp with the 16-bit GGUF of the same model | replay at 1 and 8, and end to end | no direction hypothesised |

The two engines read grammars from different fields:

- vLLM reads `structured_outputs.grammar`.
- llama.cpp reads a top-level `grammar`.

`bench.dialect` moves the grammar to the right field for each engine. A JSON schema goes
in `response_format` for both.

## Running it

None of these runs starts before the registration tag `prereg-study3` exists (H7). Each
needs the owner's approval to start the workflows (H3). Offline, everything runs against
the fake model and a fake server:

```bash
uv run python -m scripts.serving record --model fake --out data/serving/replay.jsonl
uv run python -m scripts.serving e2e --url x --model fake --dry
```

Runs against the fake model write to `data/dryrun/records`, which is not committed. The
site never shows a dry run.

## Limits stated with every result

- One card (T4), one model, one revision, one date. The record names each.
- The replay reflects the arms' requests on development companies, not real users.
- The hourly price is a list price on the date in the record. It is not a quote.
