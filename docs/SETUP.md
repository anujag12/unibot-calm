# Setup guide

This guide takes you from an empty folder to a running UniBot.

If you only want to try UniBot, open `colab/UniBot_Colab.ipynb` in Google Colab. It does all of these steps on Colab's GPU.

## Local or cloud: which way fits your computer?

UniBot needs a language model. There are two ways to get one.

| | Local, with Ollama | Cloud, with GLM-4.7-Flash |
| --- | --- | --- |
| Choose it if | You have an Apple Silicon Mac, or a computer with a strong graphics card | Your computer cannot run a language model |
| Keys | Rasa licence | Rasa licence and free Cloudflare token |
| Disk space | About 7 GB | About 3 GB |
| Speed in my tests | Half of the answers within 5.5 s, all within 23 s | Half of the answers within 0.5 s, 90% within 2.3 s, slowest 16.2 s, in 153 test conversations |
| Text and voice | Yes | Yes |
| Photo of something broken | Yes | No, UniBot asks you to describe it instead |
| Where the chat text goes | It stays on your computer | To Cloudflare, an outside company |

Cloudflare's free plan is enough for about 700 questions a day by my measurement. [Cloudflare says](https://developers.cloudflare.com/workers-ai/platform/data-usage/)
that it does not train on your messages. If your computer can do it, the local way keeps everything on your computer. The steps below say where the two ways differ.

## What do you need?

| Need | Version or size | Notes |
| --- | --- | --- |
| Computer | Tested only on an Apple M4 Mac with 16 GB memory | See "Other computers" below |
| Disk space | About 7 GB local, 3 GB cloud | The language model is 4 GB, the Python packages 2.4 GB |
| [Git](https://git-scm.com) | any | To download the project |
| [uv](https://docs.astral.sh/uv/) | any | Installs Python 3.11 and the packages |
| [Ollama](https://ollama.com) | tested with 0.35.1 | Only for the local way |
| Rasa licence key | Rasa Pro 3.22 | Free Developer Edition, see below |
| Cloudflare account | free plan | Only for the cloud way |

## Which keys do you need?

### 1. Rasa licence (always)

Rasa Pro does not train or start without a licence key.

1. Request the free Developer Edition key on [Rasa's Developer Edition page](https://rasa.com/developer-edition/).
   Rasa sends it by email. Their [licence page](https://rasa.com/docs/pro/installation/licensing/) explains the details.
2. Keep the key for the `.env` file in step 3 below. It is one long line.

Use your own key. Rasa's terms do not allow sharing it.

### 2. Cloudflare token (only for the cloud way)

1. Create a free account on [dash.cloudflare.com](https://dash.cloudflare.com).
2. Open **Workers AI** and choose **Use REST API**.
3. Create a Workers AI API token there. Copy the token, which is shown only once, and the account ID.

The free plan has a daily limit, see [Cloudflare's prices](https://developers.cloudflare.com/workers-ai/platform/pricing/).

## Installation

Run all commands in the project folder.

### Step 1: Download the project

```bash
git clone https://github.com/anujag12/unibot-calm.git
cd unibot-calm
```

### Step 2: Install the packages

There are two environments, because the packages of Rasa and of the web app do not fit together.

```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt
uv venv --python 3.11 .venv-app
uv pip install --python .venv-app/bin/python -r requirements-app.txt
```

### Step 3: Add your keys

```bash
cp .env.example .env
```

Open `.env` in an editor and fill it in:

| Name | Needed for | Value |
| --- | --- | --- |
| `RASA_LICENSE` | always | Your Rasa licence key |
| `LOCAL_API_BASE` | local | Keep `http://127.0.0.1:11434/v1` |
| `LOCAL_MODEL` | local | Keep `unibot-qwen` |
| `CLOUDFLARE_ACCOUNT_ID` | cloud | Your Cloudflare account ID |
| `CLOUDFLARE_API_TOKEN` | cloud | Your Workers AI token |

Write no spaces around the `=`. Git ignores `.env`, so your keys stay on your computer. Never commit this file.

### Step 4: Create the demo data

```bash
.venv/bin/python scripts/build_data.py
```

This creates the database with 150 invented students and the logins in `data/DEMO_LOGINS.md`. If you run it again, it replaces the
database, so chats and tickets are lost.

### Step 5: Get the language model (local way only)

For the cloud way, skip this step.

Start the Ollama app, or run `ollama serve` in its own terminal. Then:

```bash
ollama pull qwen3.5:4b-mlx
ollama create unibot-qwen -f scripts/Modelfile.local
```

The second command makes a copy with a larger context window. The default window is too small for UniBot's prompt.

### Step 6: Train the assistant

```bash
scripts/rasa.sh local train       # local way
scripts/rasa.sh hosted train      # cloud way
```

Run only the line for your way.

The trained model is saved in `assistant/models/`. Train again after you change something in `assistant/` or `data/docs/`.

## Start UniBot

For the local way, Ollama must be running. You need two terminals:

```bash
scripts/rasa.sh local run      # terminal 1: the assistant (cloud way: hosted instead of local)
scripts/app.sh                 # terminal 2: web page, photos and voice
```

Open http://127.0.0.1:8501 and log in, for example with `S1001` and `harbour-8887`. All logins are in `data/DEMO_LOGINS.md`.

The first answer takes longer, because the language model has to load. The first voice message downloads the speech model (141 MB).
Press Ctrl+C in both terminals to stop.

## Is everything working?

```bash
curl http://127.0.0.1:8501/readyz
```

The answer should be `{"ready":true,"checks":{"database":true,"assistant":true,"photo_and_voice":true}}`. This does not
test the language model. For that, ask a question about a rule, for example "How do I connect to the campus WiFi?". The answer should name
the network NH-Campus and show a source.

## What if something goes wrong?

| Problem | What to do |
| --- | --- |
| `Create .env from .env.example first` | Do step 3 |
| Rasa complains about the licence | Check `RASA_LICENSE` in `.env`: the whole key, on one line, no spaces |
| Rasa says there is no trained model | Do step 6 |
| The page opens, but answers say the assistant is not available | Check that terminal 1 is still running. Rasa needs some time to start |
| Only questions about rules fail | Local: check that Ollama is running and that `ollama list` shows `unibot-qwen`. Cloud: check the two Cloudflare lines in `.env`. Your daily limit may also be reached |
| `address already in use` | Another program uses port 5005, 8000 or 8501. Stop it, or an older UniBot that is still running |
| Dates look wrong | The demo's "today" is always Monday 11 January 2027 |

## Other computers

`qwen3.5:4b-mlx` runs only on Apple Silicon. On another computer, use the cloud way, or for the local way:

1. Choose an Ollama model that can also read images.
2. Put its name in the first line of `scripts/Modelfile.local`, then do step 5 with it.
3. Start the web page with `VISION_MODEL=<model name> scripts/app.sh`.

I have not tested this. The start scripts need Bash, so on Windows use WSL. The test results in this repository do not apply to another model.

## Docker

Do steps 1 to 6 first, then run `docker compose up --build`. Ollama stays outside Docker. GitHub builds both images on every push,
but **I have not started the containers yet**, so expect that something may need fixing. On Linux, read the notes at the top of `compose.yml` first.
