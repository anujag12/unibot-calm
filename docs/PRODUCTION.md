# Before real students could use this

UniBot is a demo with synthetic data. This page lists what is in place and what is not.

## In place
| Area | What |
| --- | --- |
| Sessions | Random token in an HttpOnly, SameSite cookie, HTTPS-only behind HTTPS. Servers and databases hold only its hash |
| Login | Slow password hash, same work for unknown IDs, limits per address and ID |
| Privacy | Own records only. Deleting a chat removes the history, the analytics rows and the Rasa events. Old data is deleted by `scripts/maintenance.py clean` |
| Analytics | Student IDs are keyed hashes. The key is kept outside the database |
| Abuse | Message limit per student, upload size and type limits, strict content policy in the page |
| Operations | Health checks, JSON request log with request IDs, pinned packages, containers without root rights |
| Quality | Unit and web tests on every push, a load test, a tool for scored test conversations |

## Missing, in this order
1. **Legal basis.** Chats are personal data. Needs the data protection officer, a privacy notice, and an agreement with any
   hosted model provider. With the local model, chat text stays on the university's own computers.
2. **Single sign-on** (Shibboleth or OpenID Connect) in place of the demo passwords. Only `unibot/auth.py` and the login page change.
3. **PostgreSQL** in place of SQLite, and Redis for the limits in `unibot/limits.py` and for Rasa's conversation lock.
   Until then, run exactly one web process and one Rasa process.
4. **A staff page for repair tickets** with roles, or a link to the university's existing ticket system.
5. **Real data feeds** for rooms, office hours, menus and records, and a process for updating the policy documents.
6. **Model capacity.** One local model serves a few students at a time. Needs a GPU server or a paid model, with a target
   answer time and a cost limit.
7. **Monitoring**: alerts on `/readyz`, answer time and the rate of "I don't know" answers; backups with a tested restore.
8. **Independent checks**: a security test, an accessibility test with real users, and a review of wrong answers by staff.

## Operating it
| Need | How |
| --- | --- |
| Is it up? | `/healthz` (process) and `/readyz` (database and assistant) |
| Request log | One JSON line per request, without message text, student IDs or chat IDs |
| Usage summary | `.venv/bin/python scripts/analyze_conversations.py` |
| Delete old data | `.venv/bin/python scripts/maintenance.py clean --days 30`, once a day |
| HTTPS | Put a proxy in front and set `UNIBOT_HTTPS=1` |
| Online demo in one container | `docker build --target cloud`, see the `Dockerfile`. Its data is new after every start, each browser sees only its own chats (`UNIBOT_SHARED=1`), and logging out deletes them, as does the end of a session (30 minutes without activity), or 24 hours at the latest (`UNIBOT_DELETE_AFTER_HOURS`) |
| Privacy notice | `/privacy`, from `webapp/privacy.html`. Needs `UNIBOT_OPERATOR` and `UNIBOT_CONTACT`; `UNIBOT_ADDRESS` is optional. The online demo does not start without the first two |

## Known limits of the current protection
- Rasa's own port has no password. It must stay on this computer or inside the container network, as it is now.
- Behind a proxy, start the web server with `--proxy-headers` and the proxy's address in `--forwarded-allow-ips`. Otherwise all
  students share one address for the login limit.
- Chat text itself is stored readable until it is deleted. Students can type personal details into it.
