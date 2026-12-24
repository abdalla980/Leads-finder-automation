# Lead finder

Searches Kleinanzeigen for people who need help with SEO or a website and sends new
matches to Telegram. Built like the House-Filtering-Automation.

## Setup

1. **Telegram:** message `@BotFather`, send `/newbot`, copy the token, and send your new bot any
   message. The chat id is the same one the house bot uses (it is your own Telegram id).
2. **GitHub:** Settings > Secrets and variables > Actions. Add `TELEGRAM_TOKEN` and
   `TELEGRAM_CHAT_ID`.
3. **Start:** Actions > lead-monitor > Run workflow. After that it checks about
   every 15 minutes and restarts itself. This needs a public repo; in a private one it only does
   one check every few hours.

## Change it

- Search terms and filters: `filters.toml`
- Try it locally without Telegram: `pip install -r requirements.txt`, then `python monitor.py`
- Tests: `python -m unittest`
