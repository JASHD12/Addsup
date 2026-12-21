# Study 3: serving the study model on a free GPU

Status: DRAFT by the coding agent (T305), not registered. The owner reads, edits and tags
(`prereg-study3`, H7).

## Workload (T601)
Prompts recorded from development companies, replayed in three shapes: one company
repeated, mixed companies, a burst.

## Comparisons, each with a hypothesis
1. Precision: 16-bit against 4-bit AWQ under vLLM, and 8, 5 and 4-bit GGUF under
   llama.cpp. Hypothesis: 4-bit raises the contradicted share by less than 2 points
   against 16-bit. Scored on contradicted share, exact copies of numbers from tool
   results, and valid tool calls.
2. Capacity: 1 to 32 parallel requests at three prompt lengths. Hypothesis: good answers
   per hour rise up to a knee and fall after it; the knee is reported.
3. Prefix caching on and off. Hypothesis: on lowers time to first token for the repeated
   company shape and changes nothing for the mixed shape.
4. Free output against JSON schema against the grammar of arm V6. Hypothesis: constrained
   output removes invalid answers at a cost in tokens per second that is reported.
5. vLLM against the llama.cpp server on the same card and model. No direction
   hypothesised.

## Measures
Time to first token, time between tokens (median, 95th and 99th percentile), tokens per
second, GPU memory, invalid answers, timeouts, good answers per hour (in time and without
a contradicted number), cost per 1,000 good answers at a public hourly price.

## Limits stated with every result
A T4 is a 2018 card with no bfloat16 and no FP8; results describe this card. One optional
run on a newer card inside credits the owner already has (H16).
