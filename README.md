# UniBot

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/anujag12/unibot-calm/blob/main/colab/UniBot_Colab.ipynb)

UniBot is a campus assistant for students, built with Rasa CALM and a language model that runs on your own computer or in the cloud.
A student logs in and asks by text or voice. UniBot answers from the university's records and policy pages, and it files repair
tickets for broken equipment.

**[Try the live demo](https://unibot.greenmoss-102344c2.belgiumcentral.azurecontainerapps.io)** with student ID `S1001` and
password `harbour-8887`. It sleeps when nobody uses it, so the first start may need a few minutes. The demo uses GLM-4.7-Flash
in the cloud and does not analyse photos.

The university is invented (**Nordhafen University**), and all names, records and documents are synthetic. The idea started
from a university course exercise; the code and data here are written separately.

![A chat with UniBot](docs/images/chat.png)

| Log in | On a phone |
| --- | --- |
| ![Login page](docs/images/login.png) | <img src="docs/images/phone.png" alt="UniBot on a phone" width="260"> |

## What can you ask?
| Topic | Example |
| --- | --- |
| Your classes | "Show my classes this week" |
| Your exams and courses | "Which exams am I registered for?" |
| Your library loans and late fees | "Show my library loans" |
| Cafeteria menu | "What is for lunch today, vegan please" |
| Rooms and services | "Where is the Student Office?" |
| Professors' office hours | "When does Professor Schmidt have office hours next week?" |
| University rules | "How do I connect to the campus WiFi?" (the answer names its source page) |
| Broken equipment | "The projector in C-201 is broken", or a photo of it |

## How it works
![UniBot architecture](docs/images/architecture.svg)

- **Fixed rules come before the language model** where an answer must be exact or must not wait: emergencies, a yes or no,
  late fees, class times, other people's records (`unibot/desk.py`).
- **The language model never decides who is asking.** Identity comes only from the login session.
- **The language model never files a ticket by itself.** Item and damage must come from the student's words or photo,
  the room must exist, and only the student's own yes files the ticket.
- **Rules are answered from documents with sources**, or with "I don't know".

`docs/ARCHITECTURE.md` shows the path of a message and of a repair ticket step by step.

## Two ways to run it
| | Google Colab | Your own computer |
| --- | --- | --- |
| Good for | Trying UniBot quickly | Working on the code |
| You install | Nothing | uv, and Ollama for a local model |
| You need | A Google account and your own free Rasa key | Your own free Rasa key; tested only on Apple Silicon |
| Language model | Runs on Colab's GPU | Runs on your computer, or in the cloud with GLM-4.7-Flash if your computer is too weak |
| Start here | [`colab/`](colab/) or the badge at the top | [`docs/SETUP.md`](docs/SETUP.md) |

### In Google Colab
1. Click the **Open in Colab** badge at the top of this page and choose a T4 GPU (Runtime > Change runtime type).
2. Get a free key on [Rasa's Developer Edition page](https://rasa.com/developer-edition/).
3. Add it in Colab Secrets (the key symbol on the left) as `RASA_LICENSE`, with notebook access on. Never type the key into a cell.
4. Choose **Runtime > Run all** and wait until step 6 says "UniBot is ready".
5. In step 7, click **Open UniBot** and log in, for example with `S1001` and `harbour-8887`. More logins stand next to the button.

### On your own computer
Follow [`docs/SETUP.md`](docs/SETUP.md). It lists the requirements, the keys and each step, and it helps with common problems.
After the setup, start Ollama, then start UniBot with two terminals (the guide also explains the cloud way without Ollama):
```bash
scripts/rasa.sh local run      # terminal 1: the assistant
scripts/app.sh                 # terminal 2: the web page, at http://127.0.0.1:8501
```

### Demo logins
| Student ID | Password | Good for trying |
| --- | --- | --- |
| `S1001` | `harbour-8887` | Late library fees |
| `S1002` | `harbour-5434` | Borrowed books without late fees |
| `S1004` | `harbour-4487` | No borrowed books |

All students are invented. More logins are in [`data/DEMO_LOGINS.md`](data/DEMO_LOGINS.md).

## How well does it work?
All conversations below were written for testing, not by real students.

| Test | Result |
| --- | --- |
| Local model: 67 scenarios, 10 simulated students one after another | 67 of 67, median answer 5.5 s, slowest 22.2 s |
| Local model: 83 conversations, most of which once failed | 83 of 83 |
| Local model: 60 new conversations, written after the fixes before them | 39 of 60 fully right |
| GLM in the cloud: the same 83 conversations | 83 of 83 |
| GLM in the cloud: 30 new questions | 25 of 30 right |

The 67 scenarios and the 83 conversations were used while fixing, so they only show that nothing broke. The new ones are the honest
numbers. The two models cannot be compared by them, because the new GLM questions were mostly single questions, which are easier than whole
conversations. For the local model, the main findings were fixed afterwards, but I have not measured again with new conversations.
`docs/DECISIONS.md` has all results and the known gaps.

## Folders
| Folder | Contents |
| --- | --- |
| `colab/` | Notebook for Google Colab |
| `assistant/` | Rasa settings, flows, prompts and actions |
| `unibot/` | Login, records, exact answers and repair tickets |
| `webapp/`, `vision/` | Web page; photo and voice service |
| `data/`, `scripts/` | Invented data; scripts to build, start and check |
| `tests/` | Tests and how to run them |
| `docs/` | [Setup](docs/SETUP.md), [architecture](docs/ARCHITECTURE.md), [decisions and results](docs/DECISIONS.md), [what is missing for real use](docs/PRODUCTION.md) |

## Licence
MIT, see `LICENSE`. `THIRD_PARTY.md` lists the parts made by others. Rasa Pro is not included and needs your own licence key.
