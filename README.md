# hermes-runner

Runs [Hermes Agent](https://github.com/NousResearch/hermes-agent) (Nous Research) as a Telegram bot on GitHub Actions.

- Each run lasts about 6 hours, then starts the next one; an hourly schedule is a backup.
- Model: Gemini (`GEMINI_API_KEY`), default `gemini-flash-lite-latest`.
- Hermes memory, skills and sessions are kept between runs in an encrypted Actions cache.
- Secrets: `TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, `TELEGRAM_ALLOWED_USERS` (comma separated Telegram user ids).
