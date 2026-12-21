# High Five: the closing classifier

High Five decides whether a student's message only closes the chat, such as "ok thanks" or "got it, bye". Such a message gets a thumbs-up on the student's own message and no text reply. Every other message goes on to search and the answer model as usual.

## 1. What it is and the rule it serves

High Five is five small neural networks that read the embedding of a message. Each network gives a score from 0 to 1. A thumbs-up needs all five to score at least `closing_min`.

It serves one rule, and every trade-off follows it:

- A message that needs a reply must always get a reply. "thanks, and what about the fee?" and "thanks bro, results" need a reply.
- A closing should get the thumbs-up, but it may get a text reply. A missed closing costs the student one short extra message. A wrong thumbs-up leaves a real question unanswered.
- So when in doubt, the answer is a reply.

No word list and no string matching decide whether a message is a closing. The decision must survive new wording and spelling mistakes, such as "thnks" for a closing and "thanks, cutof" for a request. A word list cannot do that.

## 2. Where it sits

`ClosingRule.closes` in `backend/app/asking/closing.py` runs before the screen and before search. It checks, in this order:

| Step | Check | Result |
|---|---|---|
| 1 | The previous app reply ends with a question mark | Not a closing. The app asked something, so "ok" is an answer. |
| 2 | The message is made only of closing emoji (the list `closing_emoji` in `backend/config.yaml`, with skin tones, U+FE0F and spaces allowed) | A closing, without High Five |
| 3 | The message has no letter or digit, or is longer than `MAX_LENGTH` (500 characters) | Not a closing. The screen gives its usual reply. |
| 4 | The message holds any question mark: `?` or one of ten other forms, such as the full-width and Arabic ones | Not a closing |
| 5 | Otherwise | The message is cleaned and High Five scores it. A score of `closing_min` (0.8, in `backend/config.yaml`) or above is a closing. |

Steps 1, 3 and 4 can only stop a thumbs-up. So High Five decides every thumbs-up given to a message with text.

## 3. Files

| File | What it holds |
|---|---|
| `backend/models/high-five/weights.npz` | The trained weights of the five networks as float32 arrays, the name of the embedding model they were trained for, and the SHA-256 digest of the examples file they were trained on |
| `backend/models/high-five/examples.json` | The 294 hand-written training messages, each with `text` and `closing` (true or false) |
| `eval/closing-test.json` | The 163 test messages, never used for training |
| `backend/scripts/train/closing.py` | The training script: it makes the training rows, fits the five networks and writes `weights.npz` |
| `backend/scripts/eval/closing.py` | The evaluation script: it runs the full closing rule on the test set and on the examples |
| `backend/app/adapters/closing_judge.py` | `ClosingModel` (the weights, scoring, save and load) and `StoredClosingJudge`, the adapter the app uses |
| `backend/app/parts.py` | `build_parts` loads `weights.npz` and builds `StoredClosingJudge` for the real parts. The fake parts use `FakeClosingJudge` instead. |

In code the part is called the closing judge. High Five is the name of the model.

## 4. How it works

1. The message is cleaned: lowercase, single spaces, the end marks `?`, `.` and `!` dropped, and short forms from the glossary expanded.
2. The embedding model bge-small-en-v1.5 turns the cleaned text into 384 numbers. It is the same model that search uses, so it is already loaded.
3. Each of the five networks reads those 384 numbers. A network has one hidden layer of 64 units with ReLU, and one output unit with a sigmoid, which gives a score from 0 to 1.
4. The score of High Five is the lowest of the five scores. So one unsure network is enough for a text reply.

`ClosingModel.scores` runs the five networks as one stacked array operation, not one after another. The weights of the five are stacked into arrays of shape (5, 384, 64), (5, 64), (5, 64) and (5,).

When the server starts, `StoredClosingJudge` checks that the weights were trained for the embedding model in use. If not, the start stops with `ValueError`. A missing weights file stops it with `FileNotFoundError`. The server never trains.

## 5. Are the five the same?

No. They share a lot, and they differ in two ways.

| | Same for all five | Different for each |
|---|---|---|
| Shape | 384 inputs, 64 hidden units, 1 output | |
| Hand-written examples | All 294, each five times | |
| Made-up rows | | Each network gets its own 2,666 rows, made with its own seed |
| Starting weights | | Each network starts from its own random numbers |

Because each network learns from different made-up rows, they make different mistakes. The weights of the first two networks have a correlation of only 0.102. On the 157 test messages that reach High Five (the other 6 are stopped by steps 1 to 4), each network alone and all five together give:

| Networks | Wrong thumbs-ups (of 87 that need a reply) | Closings caught (of 70) |
|---|---|---|
| Network 1 alone | 0 | 60 |
| Network 2 alone | 1 | 61 |
| Network 3 alone | 0 | 60 |
| Network 4 alone | 1 | 59 |
| Network 5 alone | 1 | 58 |
| All five must agree | 0 | 57 |

Three of the five, alone, would give one wrong thumbs-up each. Together they give none, and they lose only a few closings. The five disagree on 6 test messages. Some scores of single messages, one per network:

| Message | Needs | Scores of the five | Result |
|---|---|---|---|
| thanks noted, results | a reply | 0.63, 0.90, 0.67, 0.94, 0.83 | Reply, because the lowest is 0.63 |
| tq sir kt | a reply | 0.24, 0.18, 0.69, 0.15, 0.22 | Reply |
| thanks dude | a thumbs-up | 0.40, 0.87, 0.80, 0.26, 0.42 | Reply, a missed closing |
| relieved, thank you! | a thumbs-up | 0.19, 0.80, 0.75, 0.80, 0.94 | Reply, a missed closing |
| thx a lot | a thumbs-up | 0.84, 0.95, 0.63, 0.80, 0.58 | Reply, a missed closing |

## 6. The data

### Hand-written examples

`backend/models/high-five/examples.json` holds 294 hand-written messages: 128 closings and 166 that need a reply.

- Closings include plain ones ("ok thanks", "got it, bye"), slang and short forms ("thnks", "thanks macha", "tq"), and short words that close a chat ("ok", "sure", "great").
- Messages that need a reply include questions without a question mark ("when is my result"), a closing with a question added ("ok but when is the exam"), complaints ("thanks but that is wrong"), greetings ("hi"), and short requests ("say that again", "date pls").

Each example is used five times in the training rows of each network.

### Made-up rows

`training_rows` in `backend/scripts/train/closing.py` adds 2,666 rows for each network, from a random generator seeded with that network's seed:

- 666 double closings, which are closings. Two different example closings are joined by a space, a comma or a full stop, such as "thanks, ok bye".
- 2,000 rows of "a closing plus an extra part", which need a reply, such as "thanks bro, results". An example closing and an extra part are joined in one of six forms, such as "{closing}, {extra}", "{closing} and {extra}" or "{closing} {extra} pls".

The extra part comes from `extra_part`:

- One time in five, it is 2 to 6 random letters.
- Otherwise it is one word, or 30% of the time two words, from the sample documents. `document_words` reads every word of four letters or more in `data/demo/documents/*.md`: 480 words. Words that appear in the example closings are left out, which leaves 469.
- 40% of those words get one typing mistake from `typo`: a letter dropped, two neighbours swapped, or a letter doubled.

No made-up row has a question mark. So each network learns that a closing with anything added needs a reply, whatever the word and however it is spelled.

Each network trains on 4,136 rows: 1,470 from the examples and 2,666 made up.

### Test set

`eval/closing-test.json` has 163 messages that were never used in training: 70 closings and 93 that need a reply. Among them are 40 "closing plus a topic" messages, many misspelled. The examples and the test set were written for this project. They are not collected from real students.

### Public data sets looked at

| Data set | What it has | Why it is not used |
|---|---|---|
| CLINC150 (CC BY 3.0) | 150 thank-you and 150 goodbye messages among 150 intents | Voice-assistant English. With it in the training rows, wrong thumbs-ups came back: up to 4 of 40 "thanks plus a topic" messages. |
| MultiWOZ | Thank and bye labels | The labels are set by rule, not by people |
| Switchboard | Closings in phone calls | Spoken English, not typed chat |
| Hinglish sets | Code-mixed chat | No closing labels |

None of them is used for training. CLINC150 is used only for the outside check in section 8. It is not in the repository.

## 7. Training

`backend/scripts/train/closing.py` trains the five networks ahead of time. For network k (0 to 4), with `SEED` 1:

1. Make its rows with `training_rows(examples, words, 1 + k)`.
2. Embed every row with bge-small-en-v1.5. A text is embedded once, even when it appears in the rows of several networks.
3. Fit it with `fit_member` and seed 1 + k:
   - The weights start from a normal distribution with standard deviation 0.05; the biases start at zero.
   - The loss is cross-entropy with class-balanced row weights, so closings and replies count the same in total.
   - Full-batch Adam for 600 steps, learning rate 0.003, beta 0.9 and 0.999, epsilon 1e-8.
   - An L2 term of 0.0001 on the two weight matrices.

The script then stacks the five networks and writes `backend/models/high-five/weights.npz`. Training took 43 seconds on an Apple M5 laptop.

```sh
cd backend && HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.train.closing
```

It prints `examples: 294, made-up rows per member: 2666, members: 5`.

The weights file records the name of the embedding model and the SHA-256 digest of `examples.json`. So the server refuses weights made for another embedding model, and a test fails when the examples change without a retrain.

## 8. Results

From `cd backend && HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.eval.closing`, which runs the full closing rule without a previous reply:

| Measure | Result |
|---|---|
| Test messages that need a reply given a thumbs-up | 0 of 93 |
| Test closings given a thumbs-up | 57 of 70 |
| Hand-written examples that need a reply given a thumbs-up | 0 of 166 |
| Outside check: CLINC150 requests that are not closings, given a thumbs-up | 4 of 5,440 |
| Outside check: CLINC150 thank-you and goodbye messages given a thumbs-up | 19 of 60 |

Of the 4 outside thumbs-ups, 3 are closings by our own examples: "sure", "okay" and "great". One is wrong: "find for me a hotel with great reviews in ho chi minh". The outside check cannot be repeated from the repository, because CLINC150 is not in it.

## 9. Cost

### Size

| | Numbers | Bytes |
|---|---|---|
| One network | 24,705 (384 × 64 + 64 + 64 + 1) | 97 KB as float32 |
| All five | 123,525 | 483 KB as float32 |
| `weights.npz` on disk | | 484 KB |

### Memory

Loading the five networks adds about half a megabyte, too little to show in the process memory: it was 134 MB both before and after. The embedding model takes about 138 MB (the process grew from 134 MB to 272 MB), but search needs it anyway, so High Five adds no model to memory.

### Speed

| Step | Time |
|---|---|
| The five networks on one embedding | 16 microseconds at the median, 48 at the slowest of 2,000 |
| One embedding | 2.35 ms at the median, 3.25 ms at the 95th percentile |
| The full closing rule per test message, from the eval script | 2.5 ms on average, 3.3 ms at the 95th percentile, 3.7 ms at the slowest |
| The first call after a start, which loads the embedder | 40 ms |

So nearly all of the cost is the one extra embedding. A message with a question mark never reaches High Five and costs nothing more.

### In the app

When the closing check was added, the same requests were sent to the app before and after it, on the same machine and data:

| Request | Before | After |
|---|---|---|
| Saved answer, question with a question mark, median of 200 | 2.1 ms | 2.2 ms |
| Saved answer, same question without the question mark, median of 200 | not recorded | 5.8 ms, against 1.8 ms with the mark in the same run |
| Saved answer, 20 at a time, median of 1,000 | 20.3 ms | 20.1 ms |
| Off topic without a question mark, median of 50 | 7.8 ms | 12.2 ms |
| Closing message, median of 50 | 8.1 ms, slowest 5.4 s | 5.4 ms, slowest 5.9 ms |

Before the check, some closing messages went on to search and the answer model, which is where the 5.4 seconds came from. Now they stop at High Five.

## 10. Known limits

- It misses 13 of the 70 test closings, which then get a text reply. They are "thank you sir, got my answer", "phew ok thanks", "thanks sir got the hall ticket info", "relieved, thank you!", "ok will do, thanks", "got the fee date thx", "thanks pls have a great day", "thx a lot", "thanks anna", "ok maga", "thanks dude", "tq so much" and "thank uu". A closing with a topic word, such as "got the fee date thx", looks like a request to it, and the rule says that is the safe side.
- On the outside check it gave one wrong thumbs-up: "find for me a hotel with great reviews in ho chi minh". It catches only 19 of the 60 public thank-you and goodbye messages.
- After an app reply that ends with a question mark, the student always gets a text reply, even for a closing.
- Each message is judged alone, without the earlier turns of the chat.
- No wrong thumbs-up on 93 test messages does not prove that one never happens.
- The examples and the test set were written for this project, not collected from real students.

## 11. What was tried and dropped

An earlier test set of 100 messages (46 closings, 54 that need a reply) compared other classifiers with a first trained head on bge-small. Extra memory is what the classifier needs on the laptop.

| Classifier | Messages that need a reply given a thumbs-up (of 54) | Closings caught (of 46) | Average time | Worst time | Extra memory |
|---|---|---|---|---|---|
| Trained head on bge-small (chosen) | 0 | 38 | 2.7 ms | 3.6 ms | none |
| Llama 3.2 3B, 4-bit (MLX, local) | 1: "thx bro and the hall ticket?" | 45 | 461 ms | 545 ms | 2.5 GB |
| Nemotron 3.5 Super VL (remote) | 0 | 45 | 415 ms | 1,967 ms | remote |
| Nemotron 3.5 Lightning (remote) | 0 | 43 | 450 ms | 1,249 ms | remote |
| DeBERTa-v3-small, zero-shot | 1 | 17 | 13.6 ms | not recorded | 0.7 GB |
| DeBERTa-v3-base, zero-shot | 3 | 31 | 26.5 ms | not recorded | 1.6 GB |
| Qwen2.5 1.5B, 4-bit | 12 | 45 | 233 ms | not recorded | 1.4 GB |

Nemotron 3.5 Lightning refused 7 of the 100 calls for the rate limit.

The first trained head was one layer on the embedding. It gave a thumbs-up to "thanks why" (0.81), "thanks tell me more" (0.82) and "thanks bro, results" (0.865), and to 18 of 40 "closing plus a topic" messages, because no training message had that shape. These were also tried and dropped:

- A veto word list: request words that stopped a thumbs-up. It was string matching, and it could not cope with new words or spelling mistakes, so it was deleted.
- CLINC150 as training data. Wrong thumbs-ups came back, up to 4 of 40 "thanks plus a topic" messages.
- A larger model on the old data. 28 of 40 "closing plus a topic" messages still got a thumbs-up.
- The old one-layer model with the made-up rows. It missed 45 of its own 132 example closings, and "thnks" scored 0.35.
- One network alone. "thanks noted, results" scored about 0.81 in 4 of 5 training runs, which is a wrong thumbs-up.
- Five networks on the same rows, differing only in their starting numbers. They never disagreed, so "five must agree" added nothing. Each network now has its own made-up rows.

## 12. How to change it

1. Add or fix rows in `backend/models/high-five/examples.json`. A message the model gets wrong is the usual reason. Never copy a message from `eval/closing-test.json`, which must stay unseen.
2. Retrain: `cd backend && HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.train.closing`. Retrain also after a change of the embedding model.
3. Run the eval: `cd backend && HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.eval.closing`. Both "given a thumbs-up" counts for messages that need a reply must be 0.
4. Commit `examples.json` and `weights.npz` together.

## 13. Where the weights live

The weights live in this repository only.
