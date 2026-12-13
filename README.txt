AMAN OFC STORE — RAILWAY DEPLOYMENT PACKAGE

Files:
- aman_ofc_store_bot.py : main bot code with BharatPe added as a separate Add Balance method
- requirements.txt      : Python dependencies
- railway.json          : Railway start command
- Procfile              : worker start command fallback
- .gitignore            : excludes secrets and local database files

RAILWAY SETTINGS
1. Keep your existing BOT_TOKEN variable. Do not paste the bot token into the Python file.
2. Keep your current DB_PATH setting unchanged for the first deployment.
3. IMPORTANT: Do not change DB_PATH to /data/store.db unless your current live database has first been safely copied/migrated there. Otherwise the bot may open a new empty database and appear to lose users/balances.
4. If your existing database is already on a Railway Volume mounted at /data, DB_PATH should point to that exact existing database file.
5. Railway start command is: python aman_ofc_store_bot.py

BHARATPE SETUP
1. Open the bot Admin Panel.
2. Tap Change BharatPe API Key and send your NEW BharatPe API key.
3. Tap Change BharatPe UPI ID and send the BharatPe UPI ID you want saved for display/fallback.
4. Users open Add Balance, choose an amount, then choose FamApp or BharatPe.
5. BharatPe QR payment amount can include paise (for example ₹10.01). The user must pay the exact amount shown on the QR screen.
6. BharatPe QR expiry is documented as 5 minutes. The bot checks status every 10 seconds and credits the requested wallet amount only when the API reports PAID. Users can also tap Check Status.
7. The UPI ID setting is stored separately. The documented QR endpoint does not specify a UPI-ID request parameter, so the bot does not send an undocumented parameter to that endpoint.

FAMAPP
- Existing FamApp create-order, QR/payment link, verification and wallet-credit code is retained as a separate payment method.
- Existing products, users, balances and other bot features are not intentionally reset or deleted.

SECURITY
- Keep API keys and BOT_TOKEN only in Railway variables/Admin Panel, never in GitHub or source files.
- Rotate any API key or bot token that has previously been exposed in chat/logs.
- This package intentionally does not contain store.db, user data, bot_token.txt, or API credentials.

VALIDATION
- Python syntax compilation passed in the build environment.
- Full live gateway/Telegram runtime test was not possible here because the Telegram package could not be downloaded in this environment. Test with a small payment after deployment before relying on automatic crediting.
