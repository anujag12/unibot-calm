# Architecture

![UniBot architecture](images/architecture.svg)

UniBot has four running parts. The browser talks only to the web gateway.

| Part | Port | Code | What it does |
| --- | --- | --- | --- |
| Web gateway | 8501 | `webapp/`, `unibot/` | Web page, login, message limits, exact answers, chat history |
| Rasa CALM | 5005 | `assistant/` | Flows, actions and document search |
| Photo and voice service | 8000 | `vision/` | Turns speech into text, names the broken item in a photo |
| Ollama | 11434 | `scripts/Modelfile.local` | Runs the local language model |

The cloud way uses GLM-4.7-Flash at Cloudflare Workers AI in place of Ollama. It is for computers that cannot run a language model, and
for an online demo. Everything else stays the same: the flows, the exact answers, the document search and the prompts. GLM answers text
only, so recognising photos still needs Ollama. The Colab notebook uses Ollama too.

## What happens to a message?

```mermaid
flowchart TD
    M[Student sends a message] --> L{Logged in?}
    L -- no --> R[Rejected]
    L -- yes --> E{Emergency wording?}
    E -- yes --> N[Emergency numbers, at once]
    E -- no --> B{Yes, no or cancel?}
    B -- yes --> RA[Rasa continues or stops the open task]
    B -- no --> S[Fix typing mistakes]
    S --> O{Repair report open?}
    O -- "answer to the report" --> RA
    O -- "other question" --> Q[Answer it, then show the report question again]
    O -- no --> D{Exact answer known?}
    D -- yes --> X[Answer from the database or a fixed rule]
    D -- no --> C[Rasa: the language model picks a flow or the document search]
    C --> A[Answer from an action, or from a policy page with its source]
```

The order matters. An emergency must not wait for a language model, and a late fee must be calculated, not guessed.

## How is a repair ticket filed?

```mermaid
sequenceDiagram
    actor S as Student
    participant G as Web gateway
    participant V as Photo service
    participant R as Rasa
    participant D as unibot.db
    S->>G: Photo of a broken chair
    G->>V: Photo
    V-->>G: Suggested item and damage
    G->>R: Start the repair report
    R-->>S: Asks for anything missing, such as the room
    S->>R: Room C-201 (through the gateway)
    R->>D: Does the room exist?
    R-->>S: Shall I report this? Yes or No
    S->>R: Yes
    R->>D: Save the ticket
    R-->>S: Ticket number
```

The language model cannot file a ticket by itself. The action checks that the student's own message was a yes.

## Where is the data?

There are three places.
1. `data/unibot.db` has the invented campus data and student records, the tickets, the login sessions and the chat history.
2. `data/conversation.db` has the events that Rasa stores and the usage log.
3. `data/docs/` has the policy pages for the document search. Personal records are never in the search, because a search could return another student's record.

`scripts/build_data.py` creates the first and the third. The databases are not in the repository.

## Who is asking?

The browser holds a random session token in an HttpOnly cookie. The gateway sends only a hash of this token to Rasa, and the
actions look up the student from that hash. So neither the chat text nor the language model can change who is asking.

The reasons for these choices are in `DECISIONS.md`.
