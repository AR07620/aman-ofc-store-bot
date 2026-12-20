import os
import json
import html
import asyncio
import re
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, ContextTypes, CallbackQueryHandler,
    MessageHandler, filters
)
from telegram.constants import ParseMode

# Set BOT_TOKEN in your hosting environment. Do not put the token in this file.
TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is missing.")

DATA_DIR = os.getenv("DATA_DIR", "/data")
os.makedirs(DATA_DIR, exist_ok=True)
DATA_FILE = os.path.join(DATA_DIR, "bot_data.json")
USER_FILE = os.path.join(DATA_DIR, "users.txt")  # Imported once for compatibility with the old version.
MAX_ADMINS = 20
DEFAULT_DATA = {
    "admins": [8133997796],
    "channels": [
        "https://t.me/+Jc3KV85rwpwxNzM1",
        "https://t.me/+Jc3KV85rwpwxNzM1",
        "https://t.me/+Jc3KV85rwpwxNzM1",
        "https://t.me/+Jc3KV85rwpwxNzM1",
        "https://t.me/+Jc3KV85rwpwxNzM1",
        "https://t.me/+Jc3KV85rwpwxNzM1",
        "https://t.me/+Jc3KV85rwpwxNzM1"
    ],
    "verify_channels": [],
    "verify_link": "https://t.me/+Jc3KV85rwpwxNzM1",
    "get_key_link": "https://t.me/+Jc3KV85rwpwxNzM1",
    "welcome_photo": "https://i.supaimg.com/909b241b-20b8-4ec6-8270-d5d10a4547aa/b055aa12-5184-4286-bcbe-11634641986d.jpg",
    "welcome_video": None,
    "welcome_voice": None,
    "welcome_voice_text": None,
    "welcome_caption": None,
    "button_names": {},
    "users": {},
    "notify_admins": True,
    "maintenance": False,
    "admin_log": []
}

def load_data():
    data = dict(DEFAULT_DATA)
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                data.update(saved)
        except (OSError, json.JSONDecodeError):
            pass
    # Migrate old users.txt records if no user records have been saved yet.
    if not data.get("users") and os.path.exists(USER_FILE):
        try:
            with open(USER_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip().isdigit():
                        uid = int(line.strip())
                        data["users"][str(uid)] = {"id": uid, "first_name": "", "username": None}
        except OSError:
            pass
    return data

DATA = load_data()
BUTTON_EMOJI = DATA.get("button_emoji", "")
ADMINS = [int(x) for x in DATA.get("admins", DEFAULT_DATA["admins"])]
CHANNELS = list(DATA.get("channels", DEFAULT_DATA["channels"]))
VERIFY_CHANNELS = list(DATA.get("verify_channels", []))
WAITING_FOR = {}
BROADCAST_STOP = False

WELCOME_PHOTO = DATA.get("welcome_photo")
WELCOME_VIDEO = DATA.get("welcome_video")
WELCOME_VOICE = DATA.get("welcome_voice")
WELCOME_VOICE_TEXT = DATA.get("welcome_voice_text")
WELCOME_CAPTION = DATA.get("welcome_caption")
GET_KEY_LINK = DATA.get("get_key_link", DEFAULT_DATA["get_key_link"])
VERIFY_LINK = DATA.get("verify_link", DEFAULT_DATA["verify_link"])

def save_data():
    DATA.update({
        "admins": ADMINS,
        "channels": CHANNELS,
        "verify_channels": VERIFY_CHANNELS,
        "welcome_photo": WELCOME_PHOTO,
        "welcome_video": WELCOME_VIDEO,
        "welcome_voice": WELCOME_VOICE,
        "welcome_voice_text": WELCOME_VOICE_TEXT,
        "welcome_caption": WELCOME_CAPTION,
        "get_key_link": GET_KEY_LINK,
        "verify_link": VERIFY_LINK,
        "button_emoji": BUTTON_EMOJI,
    })
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(DATA, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_FILE)

def is_admin(user_id):
    return user_id in ADMINS

def button(text, **kwargs):
    # Button labels stay emoji-free unless the admin sets one custom emoji.
    label = f"{BUTTON_EMOJI} {text}" if BUTTON_EMOJI else text
    return InlineKeyboardButton(label, **kwargs)

def valid_link(value):
    return bool(value and re.match(r"^https?://(t\.me|telegram\.me)/", value.strip(), re.I))

def log_admin(user_id, action):
    DATA.setdefault("admin_log", []).append({"admin_id": user_id, "action": action})
    DATA["admin_log"] = DATA["admin_log"][-100:]
    save_data()

async def notify_admins(context, user, event="🆕 New user started the bot"):
    if not DATA.get("notify_admins", True):
        return
    username = f"@{user.username}" if user.username else "Not set"
    text = (
        f"🚬 <b>{html.escape(event)}</b>\n\n"
        f"👤 Name: <b>{html.escape(user.full_name or 'Unknown')}</b>\n"
        f"🔗 Username: <b>{html.escape(username)}</b>\n"
        f"🆔 User ID: <code>{user.id}</code>"
    )
    for admin_id in ADMINS:
        try:
            await context.bot.send_message(admin_id, text, parse_mode=ParseMode.HTML)
        except Exception:
            pass

def build_admin_panel_text():
    return (
        "🚬 <b>ADMIN CONTROL PANEL</b>\n\n"
        f"👥 Total Users: <b>{len(DATA.get('users', {}))}</b>\n"
        f"⭐ Total Admins: <b>{len(ADMINS)}/{MAX_ADMINS}</b>\n"
        f"📢 Start Channel Slots: <b>{len(CHANNELS)}</b>\n"
        f"🛡 Verify Channels: <b>{len(VERIFY_CHANNELS)}</b>\n"
        f"🔔 User Notifications: <b>{'ON' if DATA.get('notify_admins', True) else 'OFF'}</b>\n"
        f"🧰 Maintenance: <b>{'ON' if DATA.get('maintenance') else 'OFF'}</b>"
    )

def build_admin_keyboard():
    # Preserve the original colored admin-button pattern: blue=primary,
    # green=success, red=danger.
    rows = [
        [button("Photo", callback_data="set_photo", style="primary"), button("Video", callback_data="set_video", style="primary")],
        [button("Voice", callback_data="set_voice", style="primary"), button("Voice Text", callback_data="set_voice_text", style="primary")],
        [button("Remove Voice", callback_data="remove_voice", style="danger")],
        [button("Caption", callback_data="set_caption", style="primary"), button("Set Get Key Link", callback_data="set_get_key_link", style="success")],
        [button("Set Button Emoji", callback_data="set_button_emoji", style="primary")],
        [button("Channel Management", callback_data="channel_menu", style="primary")],
        [button("Add Verify Channel", callback_data="add_verify_channel", style="success"), button("Delete Verify Channel", callback_data="del_verify_channel", style="danger")],
        [button("Add Admin", callback_data="add_admin", style="primary"), button("Remove Admin", callback_data="remove_admin", style="danger")],
        [button("Broadcast", callback_data="broadcast", style="success"), button("Stop Broadcast", callback_data="stop_broadcast", style="danger")],
        [button("User Search", callback_data="user_search", style="primary"), button("User Notifications ON/OFF", callback_data="toggle_notifications", style="success")],
        [button("Maintenance ON/OFF", callback_data="toggle_maintenance", style="danger")],
        [button("Admin Activity Log", callback_data="admin_log", style="primary"), button("Refresh", callback_data="refresh_panel", style="success")]
    ]
    return InlineKeyboardMarkup(rows)

def build_back_keyboard(target="back_to_panel"):
    return InlineKeyboardMarkup([[button("Back", callback_data=target)]])

def build_channel_menu():
    return InlineKeyboardMarkup([
        [button("Add Channel", callback_data="add_start_channel"), button("Change Slot", callback_data="change_slot")],
        [button("Delete Selected Slot", callback_data="del_start_channel"), button("Delete All Channels", callback_data="delete_all_channels")],
        [button("View All Slots", callback_data="view_slots")],
        [button("Back", callback_data="back_to_panel")]
    ])

def build_slot_keyboard(action):
    rows = []
    for i, link in enumerate(CHANNELS, 1):
        rows.append([button(f"Slot {i}", callback_data=f"{action}:{i-1}")])
    rows.append([button("Back", callback_data="channel_menu")])
    return InlineKeyboardMarkup(rows)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global WELCOME_PHOTO, WELCOME_VIDEO, WELCOME_VOICE
    user = update.effective_user
    if not user:
        return
    uid = str(user.id)
    is_new = uid not in DATA.setdefault("users", {})
    DATA["users"][uid] = {
        "id": user.id, "first_name": user.first_name or "",
        "last_name": user.last_name or "", "username": user.username
    }
    save_data()
    if is_new:
        await notify_admins(context, user)

    if DATA.get("maintenance") and not is_admin(user.id):
        await update.message.reply_text("🚬 Bot is currently under maintenance. Please try again later.")
        return

    rows, row = [], []
    for i, link in enumerate(CHANNELS, 1):
        label = DATA.get("button_names", {}).get(str(i), f"CHANNEL {i}")
        label = label.replace(" ↗", "").replace("↗", "").strip()
        row.append(button(label, url=link, style="primary"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([button("GET KEY", url=GET_KEY_LINK, style="danger")])  # Telegram inline buttons do not support a custom chocolate color.
    rows.append([button("VERIFY JOINED", url=VERIFY_LINK, style="success")])
    keyboard = InlineKeyboardMarkup(rows)

    name = html.escape(user.first_name or "User")
    caption = WELCOME_CAPTION or (
        f"🔥 <b>Welcome {name}</b>\n"
        f"🚫 <b>Join All Channels To Unlock</b>\n\n"
        f"🔗 <b>How To Get Key</b> 📈\n"
        f"🔑 <a href='{html.escape(GET_KEY_LINK, quote=True)}'><b>Get Key 🔥</b></a>"
    )
    if WELCOME_VIDEO:
        await update.message.reply_video(video=WELCOME_VIDEO, caption=caption, reply_markup=keyboard,
                                         parse_mode=ParseMode.HTML)
    elif WELCOME_PHOTO:
        await update.message.reply_photo(photo=WELCOME_PHOTO, caption=caption, reply_markup=keyboard,
                                         parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text(caption, reply_markup=keyboard, parse_mode=ParseMode.HTML)
    if WELCOME_VOICE:
        voice_caption = WELCOME_VOICE_TEXT or "🎉 🔥 VOICE MESSAGE"
        await update.message.reply_voice(voice=WELCOME_VOICE,
                                         caption=f"<b>{html.escape(voice_caption)}</b>",
                                         parse_mode=ParseMode.HTML)

async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("🚬 You are not an admin.")
        return
    await update.message.reply_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(),
                                    parse_mode=ParseMode.HTML)

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global WELCOME_PHOTO, WELCOME_VIDEO, WELCOME_VOICE, WELCOME_VOICE_TEXT, WELCOME_CAPTION
    global GET_KEY_LINK, VERIFY_LINK, BROADCAST_STOP
    q = update.callback_query
    uid, data = q.from_user.id, q.data
    if not is_admin(uid):
        await q.answer("Access denied", show_alert=True)
        return
    await q.answer()

    if data in ("refresh_panel", "back_to_panel"):
        await q.edit_message_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(),
                                  parse_mode=ParseMode.HTML)
    elif data == "channel_menu":
        await q.edit_message_text("🚬 <b>CHANNEL MANAGEMENT</b>", reply_markup=build_channel_menu(),
                                  parse_mode=ParseMode.HTML)
    elif data == "view_slots":
        if CHANNELS:
            lines = [f"<b>Slot {i}</b>: <code>{html.escape(link)}</code>" for i, link in enumerate(CHANNELS, 1)]
            text = "🚬 <b>CHANNEL SLOTS</b>\n\n" + "\n".join(lines)
        else:
            text = "🚬 No start channels configured."
        await q.edit_message_text(text, reply_markup=build_back_keyboard("channel_menu"),
                                  parse_mode=ParseMode.HTML)
    elif data == "add_start_channel":
        WAITING_FOR[uid] = "add_start_ch"
        await q.edit_message_text("🚬 Send the channel invite URL (https://t.me/...):",
                                  reply_markup=build_back_keyboard("channel_menu"))
    elif data == "change_slot":
        if not CHANNELS:
            await q.edit_message_text("🚬 No slots available.", reply_markup=build_back_keyboard("channel_menu"))
        else:
            await q.edit_message_text("🚬 Choose the slot whose link you want to replace:",
                                      reply_markup=build_slot_keyboard("change_slot"))
    elif data.startswith("change_slot:"):
        idx = int(data.split(":")[1])
        if 0 <= idx < len(CHANNELS):
            WAITING_FOR[uid] = f"change_slot:{idx}"
            await q.edit_message_text(f"🚬 Send the new link for Slot {idx+1}:",
                                      reply_markup=build_back_keyboard("channel_menu"))
    elif data == "del_start_channel":
        if not CHANNELS:
            await q.edit_message_text("🚬 No channels to delete.", reply_markup=build_back_keyboard("channel_menu"))
        else:
            await q.edit_message_text("🚬 Select the slot to delete:",
                                      reply_markup=build_slot_keyboard("delete_slot"))
    elif data.startswith("delete_slot:"):
        idx = int(data.split(":")[1])
        if 0 <= idx < len(CHANNELS):
            removed = CHANNELS.pop(idx)
            # Shift custom button labels to match the remaining slots.
            old = DATA.get("button_names", {})
            DATA["button_names"] = {str(i if i < idx+1 else i-1): v
                                    for i, v in ((int(k), v) for k, v in old.items())
                                    if i != idx+1}
            save_data()
            log_admin(uid, f"Deleted channel slot {idx+1}")
            await q.edit_message_text(f"🚬 Slot deleted:\n{html.escape(removed)}",
                                      reply_markup=build_channel_menu(), parse_mode=ParseMode.HTML)
    elif data == "delete_all_channels":
        CHANNELS.clear()
        DATA["button_names"] = {}
        save_data()
        log_admin(uid, "Deleted all start channels")
        await q.edit_message_text("🚬 All start channel slots have been deleted.",
                                  reply_markup=build_channel_menu())
    elif data == "add_verify_channel":
        WAITING_FOR[uid] = "add_verify_ch"
        await q.edit_message_text("🚬 Send verify channel URL:", reply_markup=build_back_keyboard())
    elif data == "del_verify_channel":
        if not VERIFY_CHANNELS:
            await q.edit_message_text("🚬 No verify channels configured.", reply_markup=build_back_keyboard())
        else:
            WAITING_FOR[uid] = "del_verify_ch"
            lines = "\n".join(f"{i}. {html.escape(x)}" for i, x in enumerate(VERIFY_CHANNELS, 1))
            await q.edit_message_text(f"🚬 Send the number to delete:\n\n{lines}",
                                      reply_markup=build_back_keyboard(), parse_mode=ParseMode.HTML)
    elif data == "set_photo":
        WAITING_FOR[uid] = "photo"
        await q.edit_message_text("🚬 Send a photo or image URL:", reply_markup=build_back_keyboard())
    elif data == "set_video":
        WAITING_FOR[uid] = "video"
        await q.edit_message_text("🚬 Send a video:", reply_markup=build_back_keyboard())
    elif data == "set_voice":
        WAITING_FOR[uid] = "voice"
        await q.edit_message_text("🚬 Send a voice message:", reply_markup=build_back_keyboard())
    elif data == "remove_voice":
        WELCOME_VOICE = WELCOME_VOICE_TEXT = None
        save_data()
        log_admin(uid, "Removed welcome voice")
        await q.edit_message_text("🚬 Welcome voice removed.", reply_markup=build_back_keyboard())
    elif data == "set_voice_text":
        WAITING_FOR[uid] = "voice_text"
        await q.edit_message_text("🚬 Send the voice caption text:", reply_markup=build_back_keyboard())
    elif data == "set_caption":
        WAITING_FOR[uid] = "caption"
        await q.edit_message_text("🚬 Send the new welcome caption (HTML supported):",
                                  reply_markup=build_back_keyboard())
    elif data == "set_get_key_link":
        WAITING_FOR[uid] = "get_key_link"
        await q.edit_message_text("Send the new Get Key URL:", reply_markup=build_back_keyboard())
    elif data == "set_button_emoji":
        WAITING_FOR[uid] = "button_emoji"
        current = BUTTON_EMOJI if BUTTON_EMOJI else "None"
        await q.edit_message_text(
            f"Send ONLY one emoji to show before every button.\nCurrent: {html.escape(current)}\n\nNo words or extra text.",
            reply_markup=build_back_keyboard()
        )
    elif data == "add_admin":
        WAITING_FOR[uid] = "add_admin"
        await q.edit_message_text(f"🚬 Send Telegram numeric user ID (limit {MAX_ADMINS}):",
                                  reply_markup=build_back_keyboard())
    elif data == "remove_admin":
        WAITING_FOR[uid] = "remove_admin"
        admins = "\n".join(f"• <code>{x}</code>" for x in ADMINS)
        await q.edit_message_text(f"🚬 Current admins:\n{admins}\n\nSend ID to remove:",
                                  reply_markup=build_back_keyboard(), parse_mode=ParseMode.HTML)
    elif data == "toggle_notifications":
        DATA["notify_admins"] = not DATA.get("notify_admins", True)
        save_data()
        log_admin(uid, f"User notifications {'ON' if DATA['notify_admins'] else 'OFF'}")
        await q.edit_message_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(),
                                  parse_mode=ParseMode.HTML)
    elif data == "toggle_maintenance":
        DATA["maintenance"] = not DATA.get("maintenance", False)
        save_data()
        log_admin(uid, f"Maintenance {'ON' if DATA['maintenance'] else 'OFF'}")
        await q.edit_message_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(),
                                  parse_mode=ParseMode.HTML)
    elif data == "user_search":
        WAITING_FOR[uid] = "user_search"
        await q.edit_message_text("🚬 Send a user's numeric Telegram ID:", reply_markup=build_back_keyboard())
    elif data == "admin_log":
        entries = DATA.get("admin_log", [])[-15:]
        body = "\n".join(f"• <code>{x['admin_id']}</code>: {html.escape(x['action'])}" for x in entries)
        await q.edit_message_text("🚬 <b>Recent Admin Activity</b>\n\n" + (body or "No activity yet."),
                                  reply_markup=build_back_keyboard(), parse_mode=ParseMode.HTML)
    elif data == "broadcast":
        WAITING_FOR[uid] = "broadcast"
        BROADCAST_STOP = False
        await q.edit_message_text("🚬 Send the message/media to broadcast to all users:",
                                  reply_markup=build_back_keyboard())
    elif data == "stop_broadcast":
        BROADCAST_STOP = True
        await q.answer("Broadcast stop requested.", show_alert=True)

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global WELCOME_PHOTO, WELCOME_VIDEO, WELCOME_VOICE, WELCOME_VOICE_TEXT
    global WELCOME_CAPTION, GET_KEY_LINK, BROADCAST_STOP, BUTTON_EMOJI
    user = update.effective_user
    msg = update.message
    if not user or not msg or not is_admin(user.id) or user.id not in WAITING_FOR:
        return
    state = WAITING_FOR.pop(user.id)

    if state == "photo":
        if msg.photo:
            WELCOME_PHOTO, WELCOME_VIDEO = msg.photo[-1].file_id, None
        elif msg.text and msg.text.startswith("http"):
            WELCOME_PHOTO, WELCOME_VIDEO = msg.text.strip(), None
        else:
            await msg.reply_text("🚬 Send a valid photo or image URL.")
            return
        save_data()
        log_admin(user.id, "Updated welcome photo")
        await msg.reply_text("🚬 Welcome photo updated.", reply_markup=build_admin_keyboard())
    elif state == "video":
        if not msg.video:
            await msg.reply_text("🚬 Please send a video.")
            return
        WELCOME_VIDEO, WELCOME_PHOTO = msg.video.file_id, None
        save_data()
        log_admin(user.id, "Updated welcome video")
        await msg.reply_text("🚬 Welcome video updated.", reply_markup=build_admin_keyboard())
    elif state == "voice":
        if not msg.voice:
            await msg.reply_text("🚬 Please send a voice message.")
            return
        WELCOME_VOICE = msg.voice.file_id
        save_data()
        log_admin(user.id, "Updated welcome voice")
        await msg.reply_text("🚬 Welcome voice updated.", reply_markup=build_admin_keyboard())
    elif state == "voice_text":
        WELCOME_VOICE_TEXT = msg.text or ""
        save_data()
        await msg.reply_text("🚬 Voice caption saved.", reply_markup=build_admin_keyboard())
    elif state == "caption":
        WELCOME_CAPTION = msg.text or ""
        save_data()
        await msg.reply_text("🚬 Welcome caption saved.", reply_markup=build_admin_keyboard())
    elif state == "button_emoji":
        value = (msg.text or "").strip()
        # Accept emoji-only input; reject words, digits, whitespace and URLs.
        if not value or len(value) > 16 or any(ch.isalnum() or ch.isspace() for ch in value):
            await msg.reply_text("Send ONLY one emoji, without any text.", reply_markup=build_admin_keyboard())
            return
        BUTTON_EMOJI = value
        save_data()
        log_admin(user.id, "Changed button emoji")
        await msg.reply_text("Button emoji updated for all buttons.", reply_markup=build_admin_keyboard())
    elif state == "get_key_link":
        link = (msg.text or "").strip()
        if not valid_link(link):
            await msg.reply_text("🚬 Invalid URL. Send an https://t.me/... link.")
            return
        GET_KEY_LINK = link
        save_data()
        log_admin(user.id, "Changed Get Key link")
        await msg.reply_text("🚬 Get Key link updated.", reply_markup=build_admin_keyboard())
    elif state == "add_start_ch":
        link = (msg.text or "").strip()
        if not valid_link(link):
            await msg.reply_text("🚬 Invalid channel URL. Send an https://t.me/... link.")
            return
        CHANNELS.append(link)
        save_data()
        log_admin(user.id, f"Added channel slot {len(CHANNELS)}")
        await msg.reply_text(f"🚬 Channel added in Slot {len(CHANNELS)}.", reply_markup=build_channel_menu())
    elif state.startswith("change_slot:"):
        idx = int(state.split(":")[1])
        link = (msg.text or "").strip()
        if not valid_link(link):
            await msg.reply_text("🚬 Invalid channel URL. Send an https://t.me/... link.")
            return
        if 0 <= idx < len(CHANNELS):
            CHANNELS[idx] = link
            save_data()
            log_admin(user.id, f"Changed channel slot {idx+1}")
            await msg.reply_text(f"🚬 Slot {idx+1} link replaced.", reply_markup=build_channel_menu())
    elif state == "add_verify_ch":
        link = (msg.text or "").strip()
        if not valid_link(link):
            await msg.reply_text("🚬 Invalid channel URL.")
            return
        VERIFY_CHANNELS.append(link)
        save_data()
        await msg.reply_text("🚬 Verify channel added.", reply_markup=build_admin_keyboard())
    elif state == "del_verify_ch":
        value = (msg.text or "").strip()
        if value.isdigit() and 1 <= int(value) <= len(VERIFY_CHANNELS):
            VERIFY_CHANNELS.pop(int(value)-1)
            save_data()
            await msg.reply_text("🚬 Verify channel deleted.", reply_markup=build_admin_keyboard())
        else:
            await msg.reply_text("🚬 Invalid slot number.")
    elif state == "add_admin":
        value = (msg.text or "").strip()
        if value.isdigit():
            new_id = int(value)
            if new_id in ADMINS:
                await msg.reply_text("🚬 This user is already an admin.")
            elif len(ADMINS) >= MAX_ADMINS:
                await msg.reply_text("🚬 Admin limit reached.")
            else:
                ADMINS.append(new_id)
                save_data()
                log_admin(user.id, f"Added admin {new_id}")
                await msg.reply_text(f"🚬 Admin {new_id} added permanently.", reply_markup=build_admin_keyboard())
        else:
            await msg.reply_text("🚬 Send a valid numeric user ID.")
    elif state == "remove_admin":
        value = (msg.text or "").strip()
        if value.isdigit():
            target = int(value)
            if target == user.id:
                await msg.reply_text("🚬 You cannot remove yourself here.")
            elif target in ADMINS:
                ADMINS.remove(target)
                save_data()
                log_admin(user.id, f"Removed admin {target}")
                await msg.reply_text(f"🚬 Admin {target} removed permanently.", reply_markup=build_admin_keyboard())
            else:
                await msg.reply_text("🚬 This ID is not an admin.")
        else:
            await msg.reply_text("🚬 Send a valid numeric user ID.")
    elif state == "user_search":
        value = (msg.text or "").strip()
        record = DATA.get("users", {}).get(value)
        if record:
            uname = "@" + record["username"] if record.get("username") else "Not set"
            result = (f"🚬 <b>User Found</b>\nID: <code>{value}</code>\n"
                      f"Name: {html.escape(record.get('first_name',''))} "
                      f"{html.escape(record.get('last_name',''))}\nUsername: {html.escape(uname)}")
        else:
            result = "🚬 User not found."
        await msg.reply_text(result, parse_mode=ParseMode.HTML, reply_markup=build_admin_keyboard())
    elif state == "broadcast":
        users = list(DATA.get("users", {}).keys())
        status = await msg.reply_text(f"🚬 Broadcasting to {len(users)} users...")
        success = failed = 0
        BROADCAST_STOP = False
        for uid in users:
            if BROADCAST_STOP:
                break
            try:
                await context.bot.copy_message(chat_id=int(uid), from_chat_id=msg.chat_id,
                                               message_id=msg.message_id)
                success += 1
            except Exception:
                failed += 1
            await asyncio.sleep(0.05)
        await status.edit_text(
            f"🚬 <b>Broadcast {'stopped' if BROADCAST_STOP else 'completed'}</b>\n"
            f"🟢 Success: {success}\n🔴 Failed: {failed}",
            parse_mode=ParseMode.HTML
        )

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    print(f"Bot error: {context.error!r}")

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("adminpanel", admin_cmd))
    app.add_handler(CallbackQueryHandler(admin_callback))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, message_handler))
    app.add_error_handler(error_handler)
    app.run_polling()

if __name__ == "__main__":
    main()
