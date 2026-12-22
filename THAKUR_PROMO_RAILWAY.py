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
ACCESS_FILE = os.getenv("ACCESS_FILE", os.path.join(DATA_DIR, "access_control.json"))
USER_FILE = os.path.join(DATA_DIR, "users.txt")  # Imported once for compatibility with the old version.
MAX_ADMINS = 20
DEFAULT_DATA = {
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
    "channel_enabled": [],
    "channel_emojis": {},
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

def load_access_control():
    """Load the single owner and owner-managed admins from a separate JSON file."""
    if os.path.exists(ACCESS_FILE):
        try:
            with open(ACCESS_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                owner_id = saved.get("owner_id")
                admins = saved.get("admins", [])
                if str(owner_id).isdigit() and int(owner_id) > 0 and isinstance(admins, list):
                    owner_id = int(owner_id)
                    return {"owner_id": owner_id,
                            "admins": sorted({int(x) for x in admins if str(x).isdigit()
                                              and int(x) > 0 and int(x) != owner_id})}
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass

    # First-run fallback comes from an environment variable, never a Python literal.
    configured_owner = os.getenv("OWNER_ID", "").strip()
    if not configured_owner.isdigit() or int(configured_owner) <= 0:
        raise RuntimeError(
            f"Missing or invalid access-control file: {ACCESS_FILE}. "
            "Create it with an owner_id and admins list."
        )
    default = {"owner_id": int(configured_owner), "admins": []}
    save_access_control(default["owner_id"], default["admins"])
    return default

def save_access_control(owner_id=None, admins=None):
    payload = {
        "owner_id": int(OWNER_ID if owner_id is None else owner_id),
        "admins": sorted({int(x) for x in (ADMINS if admins is None else admins)
                          if str(x).isdigit() and int(x) != int(OWNER_ID if owner_id is None else owner_id)})
    }
    os.makedirs(os.path.dirname(ACCESS_FILE) or ".", exist_ok=True)
    tmp = ACCESS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ACCESS_FILE)

_ACCESS = load_access_control()
OWNER_ID = int(_ACCESS["owner_id"])
ADMINS = list(_ACCESS["admins"])
BUTTON_EMOJI = DATA.get("button_emoji", "")
CHANNELS = list(DATA.get("channels", DEFAULT_DATA["channels"]))
VERIFY_CHANNELS = list(DATA.get("verify_channels", []))
CHANNEL_ENABLED = list(DATA.get("channel_enabled", []))
CHANNEL_EMOJIS = dict(DATA.get("channel_emojis", {}))
while len(CHANNEL_ENABLED) < len(CHANNELS):
    CHANNEL_ENABLED.append(True)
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
        "channels": CHANNELS,
        "channel_enabled": CHANNEL_ENABLED,
        "channel_emojis": CHANNEL_EMOJIS,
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

def is_owner(user_id):
    return int(user_id) == OWNER_ID

def is_admin(user_id):
    return is_owner(user_id) or int(user_id) in ADMINS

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
        "👑 <b>ADMIN CONTROL PANEL — Premium</b>\\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━\\n\\n"
        "💬 <i>Boss, bas link set karo — bot seedha channel buttons dikha dega. "
        "Koi verification, forward ya ID nahi.</i>\\n\\n"
        "📡 <b>BOT SUMMARY</b>\\n"
        f"• Total Users: <b>{len(DATA.get('users', {}))}</b>\\n"
        f"• Links: <b>{len(CHANNELS)} total</b>\\n"
        f"• Post Media: <b>{'set' if WELCOME_PHOTO or WELCOME_VIDEO else 'not set'}</b>\\n"
        f"• Voice: <b>{'ON' if WELCOME_VOICE else 'OFF'}</b>\\n"
        f"• Voice Caption: <b>{'set' if WELCOME_VOICE_TEXT else 'not set'}</b>\\n"
        f"• Verify Link: <b>{'set' if VERIFY_LINK else 'not set'}</b>\\n"
        f"• Maintenance: <b>{'ON' if DATA.get('maintenance') else 'OFF'}</b>\\n\\n"
        f"• Current Owner: <code>{OWNER_ID}</code>\\n"
        f"• Admins: <b>{len(ADMINS)}</b>\\n\\n"
        "🌐 <b>Select a control module:</b>"
    )


def build_admin_keyboard(user_id=None):
    rows = [
        [button("➕ Add Link", callback_data="add_start_channel"),
         button("📋 Manage Links", callback_data="channel_menu")],
        [button("🖼 Post Media", callback_data="set_photo"),
         button("📝 Post Text", callback_data="set_caption")],
        [button("🏷 Store Name", callback_data="store_name"),
         button("🎙 Set Voice", callback_data="set_voice")],
        [button("💬 Voice Caption", callback_data="set_voice_text"),
         button("🔊 Voice ON/OFF", callback_data="toggle_voice")],
        [button("🛠 Maintenance ON/OFF", callback_data="toggle_maintenance"),
         button("✅ Verify Button Link", callback_data="set_verify_link")],
        *([[button("👑 Add Admin", callback_data="add_admin"),
           button("👨‍💼 Manage Admins", callback_data="remove_admin")],
          [button("🔁 Transfer Ownership", callback_data="transfer_ownership")]]
          if user_id is not None and is_owner(user_id) else []),
        [button("👁 Preview Post", callback_data="preview_post"),
         button("🔄 Refresh", callback_data="refresh_panel")],
        [button("📢 Broadcast System", callback_data="broadcast")],
        [button("📊 Stats & Analytics", callback_data="stats_analytics")],
        [button("⛔ Manage Members", callback_data="manage_members")],
        [button("🗑 Remove Media", callback_data="remove_media"),
         button("♻️ Reset Text", callback_data="reset_text")]
    ]
    return InlineKeyboardMarkup(rows)

def build_back_keyboard(target="back_to_panel"):
    return InlineKeyboardMarkup([[button("Back", callback_data=target)]])

def build_channel_menu():
    rows = []
    for i in range(len(CHANNELS)):
        enabled = i >= len(CHANNEL_ENABLED) or CHANNEL_ENABLED[i]
        state_icon = "🟢" if enabled else "🔴"
        rows.append([
            button(state_icon, callback_data=f"ch_toggle:{i}", style="success" if enabled else "danger"),
            button("🔗", callback_data=f"ch_link:{i}", style="primary"),
            button("😄", callback_data=f"ch_emoji:{i}", style="primary"),
            button("🏷", callback_data=f"ch_name:{i}", style="primary"),
            button("⬆️", callback_data=f"ch_up:{i}", style="primary"),
            button("⬇️", callback_data=f"ch_down:{i}", style="primary"),
            button("🗑", callback_data=f"ch_delete:{i}", style="danger")
        ])
    rows.append([button("➕ Add Link", callback_data="add_start_channel", style="success")])
    rows.append([button("🏠 Main Menu", callback_data="back_to_panel", style="primary")])
    return InlineKeyboardMarkup(rows)


def build_channel_menu_text():
    lines = []
    names = DATA.get("button_names", {})
    for i, link in enumerate(CHANNELS, 1):
        enabled = i - 1 >= len(CHANNEL_ENABLED) or CHANNEL_ENABLED[i - 1]
        state = "🟢" if enabled else "🔴"
        emoji = CHANNEL_EMOJIS.get(str(i), "😄")
        name = names.get(str(i), f"Channel {i}")
        lines.append(f"{i}. {state} <b>{html.escape(name)}</b> {emoji}\\n{html.escape(link)}")
    body = "\\n".join(lines) if lines else "No links added yet."
    return (
        f"🔗 <b>LINKS ({len(CHANNELS)})</b>\\n\\n{body}\\n\\n"
        "🟢/🔴 = ON/OFF · 🔗 = change link · 😄 = button emoji · "
        "🏷 = button name · ⬆️⬇️ = order · 🗑 = delete"
    )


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
        if i - 1 >= len(CHANNEL_ENABLED) or not CHANNEL_ENABLED[i - 1]:
            continue
        label = DATA.get("button_names", {}).get(str(i), f"CHANNEL {i}")
        label = label.replace(" ↗", "").replace("↗", "").strip()
        emoji = CHANNEL_EMOJIS.get(str(i), "")
        if emoji:
            label = f"{emoji} {label}"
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
    await update.message.reply_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(update.effective_user.id if update.effective_user else None),
                                    parse_mode=ParseMode.HTML)

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global WELCOME_PHOTO, WELCOME_VIDEO, WELCOME_VOICE, WELCOME_VOICE_TEXT, WELCOME_CAPTION
    global GET_KEY_LINK, VERIFY_LINK, BROADCAST_STOP
    q = update.callback_query
    uid, data = q.from_user.id, q.data
    if not is_admin(uid):
        await q.answer("Access denied", show_alert=True)
        return
    owner_actions = {"add_admin", "remove_admin", "transfer_ownership"}
    if data in owner_actions and not is_owner(uid):
        await q.answer("Only the current Owner can do this.", show_alert=True)
        return
    await q.answer()

    if data in ("refresh_panel", "back_to_panel"):
        await q.edit_message_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(uid),
                                  parse_mode=ParseMode.HTML)
    elif data.startswith(("ch_toggle:", "ch_link:", "ch_emoji:", "ch_name:",
                          "ch_up:", "ch_down:", "ch_delete:")):
        action, raw_idx = data.split(":", 1)
        idx = int(raw_idx)
        if not 0 <= idx < len(CHANNELS):
            await q.answer("Link not found.", show_alert=True)
            return
        if action == "ch_toggle":
            CHANNEL_ENABLED[idx] = not CHANNEL_ENABLED[idx]
            save_data()
            log_admin(uid, f"{'Enabled' if CHANNEL_ENABLED[idx] else 'Disabled'} channel {idx+1}")
            await q.edit_message_text(build_channel_menu_text(), reply_markup=build_channel_menu(),
                                      parse_mode=ParseMode.HTML)
        elif action == "ch_link":
            WAITING_FOR[uid] = f"change_slot:{idx}"
            await q.edit_message_text(f"🔗 Send the new URL for Channel {idx+1}:",
                                      reply_markup=build_back_keyboard("channel_menu"))
        elif action == "ch_emoji":
            WAITING_FOR[uid] = f"channel_emoji:{idx}"
            await q.edit_message_text(f"Send one emoji for Channel {idx+1} (example: 😄, 🔥, 💎).",
                                      reply_markup=build_back_keyboard("channel_menu"))
        elif action == "ch_name":
            WAITING_FOR[uid] = f"channel_name:{idx}"
            await q.edit_message_text(f"Send the new button name for Channel {idx+1}:",
                                      reply_markup=build_back_keyboard("channel_menu"))
        elif action in ("ch_up", "ch_down"):
            new_idx = idx - 1 if action == "ch_up" else idx + 1
            if 0 <= new_idx < len(CHANNELS):
                CHANNELS[idx], CHANNELS[new_idx] = CHANNELS[new_idx], CHANNELS[idx]
                CHANNEL_ENABLED[idx], CHANNEL_ENABLED[new_idx] = CHANNEL_ENABLED[new_idx], CHANNEL_ENABLED[idx]
                for mapping in (DATA.setdefault("button_names", {}), CHANNEL_EMOJIS):
                    left, right = str(idx + 1), str(new_idx + 1)
                    lv, rv = mapping.get(left), mapping.get(right)
                    if rv is None: mapping.pop(left, None)
                    else: mapping[left] = rv
                    if lv is None: mapping.pop(right, None)
                    else: mapping[right] = lv
                save_data()
                log_admin(uid, f"Moved channel to position {new_idx+1}")
            await q.edit_message_text(build_channel_menu_text(), reply_markup=build_channel_menu(),
                                      parse_mode=ParseMode.HTML)
        elif action == "ch_delete":
            CHANNELS.pop(idx)
            CHANNEL_ENABLED.pop(idx)
            for mapping in (DATA.setdefault("button_names", {}), CHANNEL_EMOJIS):
                old_values = dict(mapping)
                mapping.clear()
                for old_key, value in old_values.items():
                    old_number = int(old_key)
                    if old_number < idx + 1:
                        mapping[old_key] = value
                    elif old_number > idx + 1:
                        mapping[str(old_number - 1)] = value
            save_data()
            log_admin(uid, f"Deleted channel {idx+1}")
            await q.edit_message_text(build_channel_menu_text(), reply_markup=build_channel_menu(),
                                      parse_mode=ParseMode.HTML)
    elif data == "channel_menu":
        await q.edit_message_text(build_channel_menu_text(), reply_markup=build_channel_menu(),
                                  parse_mode=ParseMode.HTML)
    elif data == "view_slots":
        await q.edit_message_text(build_channel_menu_text(), reply_markup=build_channel_menu(),
                                  parse_mode=ParseMode.HTML)
    elif data == "add_start_channel":
        WAITING_FOR[uid] = "add_start_ch"
        await q.edit_message_text("🚬 Send the channel invite URL (https://t.me/...):",
                                  reply_markup=build_back_keyboard("channel_menu"))
    elif data == "change_slot":
        if not CHANNELS:
            await q.edit_message_text("🚬 No slots available.
