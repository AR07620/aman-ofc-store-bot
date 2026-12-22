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
            if idx < len(CHANNEL_ENABLED):
                CHANNEL_ENABLED.pop(idx)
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
        CHANNEL_ENABLED.clear()
        CHANNEL_EMOJIS.clear()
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
    elif data == "toggle_voice":
        if WELCOME_VOICE:
            WELCOME_VOICE = None
            save_data()
            log_admin(uid, "Turned welcome voice OFF")
            await q.edit_message_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(uid),
                                      parse_mode=ParseMode.HTML)
        else:
            WAITING_FOR[uid] = "voice"
            await q.edit_message_text("Send a voice message to turn Voice ON:",
                                      reply_markup=build_back_keyboard())
    elif data == "set_verify_link":
        WAITING_FOR[uid] = "verify_link"
        await q.edit_message_text("Send the Verify Button URL (https://t.me/...):",
                                  reply_markup=build_back_keyboard())
    elif data == "remove_media":
        WELCOME_PHOTO = WELCOME_VIDEO = None
        save_data()
        log_admin(uid, "Removed welcome media")
        await q.edit_message_text("Welcome media removed.", reply_markup=build_admin_keyboard(uid))
    elif data == "reset_text":
        WELCOME_CAPTION = None
        save_data()
        log_admin(uid, "Reset welcome text")
        await q.edit_message_text("Welcome text reset to the default caption.",
                                  reply_markup=build_admin_keyboard(uid))
    elif data == "transfer_ownership":
        WAITING_FOR[uid] = "transfer_ownership"
        await q.edit_message_text(
            "🔁 Send the new Owner's numeric Telegram user ID.\n"
            "The new Owner will receive all Owner permissions and your access will be removed.",
            reply_markup=build_back_keyboard())
    elif data in ("store_name", "preview_post", "stats_analytics", "manage_members"):
        labels = {"store_name": "Store Name", "preview_post": "Preview Post",
                  "stats_analytics": "Stats & Analytics", "manage_members": "Manage Members"}
        await q.answer(f"{labels[data]} setup will be added next.", show_alert=True)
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
        await q.edit_message_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(uid),
                                  parse_mode=ParseMode.HTML)
    elif data == "toggle_maintenance":
        DATA["maintenance"] = not DATA.get("maintenance", False)
        save_data()
        log_admin(uid, f"Maintenance {'ON' if DATA['maintenance'] else 'OFF'}")
        await q.edit_message_text(build_admin_panel_text(), reply_markup=build_admin_keyboard(uid),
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
    global WELCOME_CAPTION, GET_KEY_LINK, BROADCAST_STOP, BUTTON_EMOJI, OWNER_ID
    user = update.effective_user
    msg = update.message
    if not user or not msg or not is_admin(user.id) or user.id not in WAITING_FOR:
        return
    state = WAITING_FOR.pop(user.id)
    if state in {"add_admin", "remove_admin", "transfer_ownership"} and not is_owner(user.id):
        await msg.reply_text("Only the current Owner can manage ownership and admins.")
        return

    if state == "transfer_ownership":
        value = (msg.text or "").strip()
        if not value.isdigit() or int(value) <= 0:
            await msg.reply_text("Send a valid numeric Telegram user ID.")
            WAITING_FOR[user.id] = "transfer_ownership"
            return
        new_owner = int(value)
        if new_owner == OWNER_ID:
            await msg.reply_text("This user is already the current Owner.")
            return
        old_owner = OWNER_ID
        # Transfer all Owner authority atomically in the separate access file.
        new_admins = [admin_id for admin_id in ADMINS if admin_id != new_owner and admin_id != old_owner]
        save_access_control(new_owner, new_admins)
        OWNER_ID = new_owner
        ADMINS[:] = new_admins
        WAITING_FOR.clear()
        DATA.setdefault("admin_log", []).append({
            "admin_id": old_owner, "action": f"Transferred ownership to {new_owner}"})
        DATA["admin_log"] = DATA["admin_log"][-100:]
        save_data()
        await msg.reply_text(
            f"Ownership transferred to <code>{new_owner}</code>. Your Owner access has been removed.",
            parse_mode=ParseMode.HTML)
    elif state == "photo":
        if msg.photo:
            WELCOME_PHOTO, WELCOME_VIDEO = msg.photo[-1].file_id, None
        elif msg.text and msg.text.startswith("http"):
            WELCOME_PHOTO, WELCOME_VIDEO = msg.text.strip(), None
        else:
            await msg.reply_text("🚬 Send a valid photo or image URL.")
            return
        save_data()
        log_admin(user.id, "Updated welcome photo")
        await msg.reply_text("🚬 Welcome photo updated.", reply_markup=build_admin_keyboard(user.id))
    elif state == "video":
        if not msg.video:
            await msg.reply_text("🚬 Please send a video.")
            return
        WELCOME_VIDEO, WELCOME_PHOTO = msg.video.file_id, None
        save_data()
        log_admin(user.id, "Updated welcome video")
        await msg.reply_text("🚬 Welcome video updated.", reply_markup=build_admin_keyboard(user.id))
    elif state == "voice":
        if not msg.voice:
            await msg.reply_text("🚬 Please send a voice message.")
            return
        WELCOME_VOICE = msg.voice.file_id
        save_data()
        log_admin(user.id, "Updated welcome voice")
        await msg.reply_text("🚬 Welcome voice updated.", reply_markup=build_admin_keyboard(user.id))
    elif state == "voice_text":
        WELCOME_VOICE_TEXT = msg.text or ""
        save_data()
        await msg.reply_text("🚬 Voice caption saved.", reply_markup=build_admin_keyboard(user.id))
    elif state == "caption":
        WELCOME_CAPTION = msg.text or ""
        save_data()
        await msg.reply_text("🚬 Welcome caption saved.", reply_markup=build_admin_keyboard(user.id))
    elif state == "button_emoji":
        value = (msg.text or "").strip()
        # Accept emoji-only input; reject words, digits, whitespace and URLs.
        if not value or len(value) > 16 or any(ch.isalnum() or ch.isspace() for ch in value):
            await msg.reply_text("Send ONLY one emoji, without any text.", reply_markup=build_admin_keyboard(user.id))
            return
        BUTTON_EMOJI = value
        save_data()
        log_admin(user.id, "Changed button emoji")
        await msg.reply_text("Button emoji updated for all buttons.", reply_markup=build_admin_keyboard(user.id))
    elif state == "verify_link":
        link = (msg.text or "").strip()
        if not valid_link(link):
            await msg.reply_text("Invalid URL. Send an https://t.me/... link.")
            WAITING_FOR[user.id] = "verify_link"
            return
        VERIFY_LINK = link
        save_data()
        log_admin(user.id, "Changed Verify Button link")
        await msg.reply_text("Verify Button link updated.", reply_markup=build_admin_keyboard(user.id))
    elif state == "get_key_link":
        link = (msg.text or "").strip()
        if not valid_link(link):
            await msg.reply_text("🚬 Invalid URL. Send an https://t.me/... link.")
            return
        GET_KEY_LINK = link
        save_data()
        log_admin(user.id, "Changed Get Key link")
        await msg.reply_text("🚬 Get Key link updated.", reply_markup=build_admin_keyboard(user.id))
    elif state == "add_start_ch":
        link = (msg.text or "").strip()
        if not valid_link(link):
            await msg.reply_text("🚬 Invalid channel URL. Send an https://t.me/... link.")
            return
        CHANNELS.append(link)
        CHANNEL_ENABLED.append(True)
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
    elif state.startswith("channel_emoji:"):
        idx = int(state.split(":")[1])
        value = (msg.text or "").strip()
        if not value or len(value) > 16 or any(ch.isalnum() or ch.isspace() for ch in value):
            await msg.reply_text("Send one emoji only, without words.")
            WAITING_FOR[user.id] = state
            return
        CHANNEL_EMOJIS[str(idx + 1)] = value
        save_data()
        log_admin(user.id, f"Changed emoji for Channel {idx+1}")
        await msg.reply_text(build_channel_menu_text(), reply_markup=build_channel_menu(),
                             parse_mode=ParseMode.HTML)
    elif state.startswith("channel_name:"):
        idx = int(state.split(":")[1])
        value = (msg.text or "").strip()
        if not value or len(value) > 40:
            await msg.reply_text("Button name must be 1–40 characters.")
            WAITING_FOR[user.id] = state
            return
        DATA.setdefault("button_names", {})[str(idx + 1)] = value
        save_data()
        log_admin(user.id, f"Changed name for Channel {idx+1}")
        await msg.reply_text(build_channel_menu_text(), reply_markup=build_channel_menu(),
                             parse_mode=ParseMode.HTML)
    elif state == "add_verify_ch":
        link = (msg.text or "").strip()
        if not valid_link(link):
            await msg.reply_text("🚬 Invalid channel URL.")
            return
        VERIFY_CHANNELS.append(link)
        save_data()
        await msg.reply_text("🚬 Verify channel added.", reply_markup=build_admin_keyboard(user.id))
    elif state == "del_verify_ch":
        value = (msg.text or "").strip()
        if value.isdigit() and 1 <= int(value) <= len(VERIFY_CHANNELS):
            VERIFY_CHANNELS.pop(int(value)-1)
            save_data()
            await msg.reply_text("🚬 Verify channel deleted.", reply_markup=build_admin_keyboard(user.id))
        else:
            await msg.reply_text("🚬 Invalid slot number.")
    elif state == "add_admin":
        value = (msg.text or "").strip()
        if value.isdigit():
            new_id = int(value)
            if new_id == OWNER_ID:
                await msg.reply_text("🚬 The current Owner cannot be added as an Admin.")
            elif new_id in ADMINS:
                await msg.reply_text("🚬 This user is already an admin.")
            elif len(ADMINS) >= MAX_ADMINS:
                await msg.reply_text("🚬 Admin limit reached.")
            else:
                ADMINS.append(new_id)
                save_access_control()
                save_data()
                log_admin(user.id, f"Added admin {new_id}")
                await msg.reply_text(f"🚬 Admin {new_id} added permanently.", reply_markup=build_admin_keyboard(user.id))
        else:
            await msg.reply_text("🚬 Send a valid numeric user ID.")
    elif state == "remove_admin":
        value = (msg.text or "").strip()
        if value.isdigit():
            target = int(value)
            if target == OWNER_ID:
                await msg.reply_text("🚬 The Owner cannot be removed as an Admin.")
            elif target in ADMINS:
                ADMINS.remove(target)
                save_access_control()
                save_data()
                log_admin(user.id, f"Removed admin {target}")
                await msg.reply_text(f"🚬 Admin {target} removed permanently.", reply_markup=build_admin_keyboard(user.id))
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
        await msg.reply_text(result, parse_mode=ParseMode.HTML, reply_markup=build_admin_keyboard(user.id))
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
