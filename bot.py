import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters
from database import init_db, get_user, add_user, get_history, add_order, get_products
from config import BOT_TOKEN, ADMIN_ID, SUPPORT_USERNAME, STORE_NAME

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

def main_menu():
    return ReplyKeyboardMarkup([
        [KeyboardButton("🔑 Shop")],
        [KeyboardButton("💰 Add Balance"), KeyboardButton("📊 History")],
        [KeyboardButton("🙂 Profile"), KeyboardButton("🎁 Referral")],
        [KeyboardButton("📢 How To"), KeyboardButton("🌐 Share")],
        [KeyboardButton("💬 Support"), KeyboardButton("🌍 Language")]
    ], resize_keyboard=True)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    add_user(u.id, u.first_name or "User", u.username or "")
    text = (
        f"🔑 — {STORE_NAME} — 🔑\n\n"
        f"Hello, {u.first_name or 'there'}!\n\n"
        "🎉 Premium digital keys and instant delivery.\n\n"
        "🔑 Wide product catalog\n"
        "🔥 Fast order processing\n"
        "💳 Payment instructions\n"
        "🎁 Referral rewards\n"
        "🛟 Admin support\n\n"
        "Tap any button below to begin."
    )
    await update.message.reply_text(text, reply_markup=main_menu())

async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    products = get_products()
    if not products:
        await update.message.reply_text("The catalog is empty. Please check back later.")
        return
    rows = [[InlineKeyboardButton(f"{p['name']} — ₹{p['price']}", callback_data=f"product:{p['id']}")] for p in products]
    await update.message.reply_text("🛍 Select a product:", reply_markup=InlineKeyboardMarkup(rows))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data
    if data.startswith("product:"):
        pid = int(data.split(":")[1])
        products = get_products()
        product = next((p for p in products if p["id"] == pid), None)
        if not product:
            await q.edit_message_text("This product is no longer available.")
            return
        await q.edit_message_text(
            f"🔑 {product['name']}\nPrice: ₹{product['price']}\n\n"
            "To place an order, contact support or follow the payment instructions in Add Balance.\n"
            "Do not send payment details or passwords to anyone."
        )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    user_id = update.effective_user.id
    t = msg.text.strip()

    if t == "🔑 Shop":
        await shop(update, context)
    elif t == "💰 Add Balance":
        await msg.reply_text(
            "💰 Balance top-up\n\n"
            "This demo does not collect payments automatically.\n"
            "Contact support for the current, verified payment instructions. "
            "Never share your UPI PIN, OTP, or password."
        )
    elif t == "📊 History":
        rows = get_history(user_id)
        if not rows:
            await msg.reply_text("No order history yet.")
        else:
            await msg.reply_text("📊 Your recent activity:\n" + "\n".join(rows))
    elif t == "🙂 Profile":
        u = get_user(user_id)
        await msg.reply_text(
            f"🙂 Profile\nName: {u['name']}\nUser ID: {user_id}\n"
            f"Username: @{u['username'] or 'not set'}\nBalance: ₹{u['balance']:.2f}"
        )
    elif t == "🎁 Referral":
        me = await context.bot.get_me()
        link = f"https://t.me/{me.username}?start=ref_{user_id}"
        await msg.reply_text(f"🎁 Your referral link:\n{link}\n\nShare it with friends.")
    elif t == "📢 How To":
        await msg.reply_text("1. Open Shop.\n2. Choose a listed product.\n3. Follow the verified support instructions.\n4. Keep your order reference for help.")
    elif t == "🌐 Share":
        me = await context.bot.get_me()
        await msg.reply_text(f"Share this bot:\nhttps://t.me/{me.username}")
    elif t == "💬 Support":
        await msg.reply_text(f"Support: @{SUPPORT_USERNAME}" if SUPPORT_USERNAME else "Support username has not been configured yet.")
    elif t == "🌍 Language":
        await msg.reply_text("Language: English (starter version). More languages can be added.")
    else:
        await msg.reply_text("Please use the menu buttons.", reply_markup=main_menu())

async def admin_add_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not ADMIN_ID or update.effective_user.id != ADMIN_ID:
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /addproduct Product_Name Price")
        return
    name = context.args[0].replace("_", " ")
    try:
        price = float(context.args[1])
        from database import add_product
        add_product(name, price)
        await update.message.reply_text(f"Added: {name} — ₹{price:.2f}")
    except ValueError:
        await update.message.reply_text("Price must be a number.")

async def post_init(app):
    init_db()

def main():
    if not BOT_TOKEN:
        raise RuntimeError("Set BOT_TOKEN in your .env file.")
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addproduct", admin_add_product))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.run_polling()

if __name__ == "__main__":
    main()
