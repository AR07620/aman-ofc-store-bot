# KEYHIVE RESELLER BOT — Railway upload package

## Deploy on Railway
1. Extract this ZIP and upload the files inside this folder to the **root** of a GitHub repository.
2. In Railway, create a project from that GitHub repository.
3. In Railway → Variables, add:
   - `BOT_TOKEN` = token from BotFather
   - `ADMIN_ID` = your numeric Telegram user ID
   - `SUPPORT_USERNAME` = support username without `@` (optional)
   - `STORE_NAME` = KEYHIVE STORE (optional)
4. Deploy. Railway uses `railway.json` to start `python bot.py`.

## Database persistence
The bot uses SQLite. Without a Railway Volume, the database may be lost when the service is redeployed. To persist it, add a Railway Volume mounted at `/data`, then set variable `DB_PATH=/data/store.db`.

## Local run
- Copy `.env.example` to `.env` and fill in the values.
- Install: `pip install -r requirements.txt`
- Run: `python bot.py`

## Admin command
`/addproduct Product_Name Price` (example: `/addproduct Premium_Key 99`)

## Included functionality and limitations
This is a starter/demo bot: start/menu, product list, profile, history, referral link, support, and admin product creation. It does **not** include automatic payments, automatic balance top-ups, reseller API integration, or automatic key delivery. Product orders are not completed inside this version.

Keep `.env` and your bot token private. Never upload `.env` to GitHub.
