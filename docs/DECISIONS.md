# Choices and reasons

| Choice | Reason |
| --- | --- |
| Rasa Pro 3.22 with CALM | Current Rasa approach; this release no longer defaults to a retired model |
| Ollama for the local model (`qwen3.5:4b-mlx`, as `unibot-qwen`) | Already installed, OpenAI-style API; `scripts/Modelfile.local` raises the context window to 8192 (the default 4096 is too small for the flow prompt) |
| Thinking switched off for the local model | With thinking on, one call took 10 s and requests timed out; off, 0.4 s |
| OpenRouter free model `nvidia/nemotron-3.5-lightning:free` | Only one of five free models answered when tested; with reasoning it took 6 to 28 s per turn, without it 1 to 3 s |
| Own search prompt (`assistant/prompts/search.jinja2`) | The small local model otherwise explained why it had no answer and cited unrelated pages |
| OpenRouter for the hosted model | One key, many models |
| all-MiniLM-L6-v2 for search embeddings | Small, runs locally, same for both setups |
| A small layer of fixed rules in front of the model (`unibot/desk.py`, `rephrase.py`, `confirm.py`) | A 4B model must not decide about emergencies, confirmations or fees. The rules read the database and name the policy page |
| SQLite | No server to run; enough for a demo with several students |
| The hash of the session token as the Rasa sender ID | The chat and the language model cannot change who is asking, and a copied database holds no usable session |
| Personal records in the database, not in search | Search could return another student's record |
| Own web page (HTML, CSS, JavaScript) on FastAPI, not Streamlit | Streamlit cannot give a real top bar, sidebar and a chat box with attach and microphone buttons. TypeScript was not used: it needs a Node toolchain, and the plain version needs no build step |
| Session token only in an HttpOnly cookie | The browser script cannot read it; the server sends only its hash to Rasa |
| Whisper `base.en` (faster-whisper) for voice, in the image service process | Local, small (141 MB); shares the one-heavy-job lock with the image model; transcript goes into the box and is not sent automatically |
| Phosphor icons (MIT) as files | No hand-drawn icons |
| Separate environments for Rasa and the web app | Their packages do not clash |

## Test results
All conversations ran on the local model through the web page's own API, with invented students. None of them
were written by real students.

| Test | Result | What it says |
| --- | --- | --- |
| 67 repeated scenarios, new wording and typing mistakes each round, rounds 2 to 12 | 59 to 66 of 67 | Fixes were made between rounds |
| The same, 10 students one after another, rounds 13 to 16 | 67, 65, 64 and 67 of 67 | Fixes between rounds; median answer 5 to 7 s |
| The same, rounds 17 to 19, after each review's fixes | 66, 66 and 66 of 67 | A different single miss each time |
| The same, round 20, after adding the class timetable | 63 of 67 | Two real mistakes, two mistakes in the test itself |
| The same, round 21, after fixing round 20 | 67 of 67 | Median answer 5.5 s, slowest 22.2 s |
| 83 conversations, most of which once failed (`tests/regression/`), 29 December 2026 | 83 of 83 | These were used while fixing, so they show no quality on new questions |
| **70 new conversations, first review** | **31 fully right** | The repeated scenarios had become too easy |
| **62 new conversations, second review, after fixing the first** | **45 fully right** (36 of 45 ordinary, 9 of 17 hard) | Side questions could disturb an open repair report |
| **60 new conversations, third review, after fixing the second** | **39 fully right** (32 of 45 ordinary, 7 of 15 hard) | No ticket without a yes, but report answers such as "does not turn on" were taken for questions |
| The free cloud model, 7 repair reports, with reasoning | 2 of 7, 10 of 22 turns over the 30 s limit | Far too slow |
| The same model without reasoning, 29 December 2026 | 10 messages, all answered in 0.7 to 3.4 s, 2 of 2 repair reports filed | Fast enough for a demo, but a very small test |

The main findings of the third review were fixed too, but no fourth set of new conversations has been run since. So the honest
number for new, unseen conversations is about two out of three, not the 67 of 67 of the repeated scenarios.

The lesson: a test set that is used while fixing stops measuring quality. The failed review conversations are now regression
tests (`tests/regression/`), and the next honest number needs new conversations again.

## What the first review found (all fixed, each with a test)
- A ticket could be filed without the student's yes, because the language model filled in the confirmation. The action now
  checks the student's own message.
- Dangerous situations started a normal repair report. Clear ones now get the security and
  emergency numbers at once, but this is a list of phrases and cannot catch every wording. Do not rely on it for safety.
- The typo fixer turned correct words into others ("tutors" became "tumors"). It now corrects only to words that the university uses.
- An old photo came back in a later report, TV and PC were not accepted as items, and damage in the first message was ignored.
- Personal library status, thesis rules and questions about other students were answered wrongly by the model. They now have
  exact answers.
- A photo sent before the page had finished shrinking it was not sent.

## What the second and third review found (these are fixed; most failed conversations are now regression tests)
- "ok thanks" could file a ticket, and a question in between could change the room of an open report. Questions in between now
  go to a second conversation, and the open question is shown again.
- Answers such as "will not close" were treated as questions, so the report did not move on.
- Many emergency wordings were missed, and some everyday sentences raised a false alarm.
- The model said that 4.3 is a pass and mixed up exam registration with re-registration. Both now have exact answers.

## The class timetable
Students ask about their own classes more often than about a professor's office hours. So every course now has one lecture and one
seminar per week, and "My classes" is a quick button. Office hours are still answered when a student types the question.
The timetable is read from the database and never written by the language model (`unibot/timetable.py`).

## Known gaps
- If a message names two broken things ("the chair and the table"), only the first one is reported.
- The model is small. An unusual wording can still get "I am not sure what you mean", or a document answer with an extra
  sentence that does not fit.
- More than two questions in one message are not split. German is out of scope.
- The photo model called a drawn chair a table. It has only been tested with drawings, not with real photos.
- Voice input works; spoken answers are not built.
- Login and message limits, shown buttons and the topic of a chat are kept in memory: fine for one web process, not for several.
- One local model answers one student at a time. With 3 to 4 students at once, an answer takes 13 to 25 s.
- GitHub builds both Docker images on every push, but the containers have not been started together yet: Docker is not installed on
  the development computer.
