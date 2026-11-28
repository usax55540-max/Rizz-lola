import os, json, threading, io
import qrcode
from flask import Flask
from telegram import Update, MessageEntity, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (ApplicationBuilder, CommandHandler, MessageHandler,
                           CallbackQueryHandler, ContextTypes, filters)

BOT_TOKEN = os.environ["BOT_TOKEN"]
PORT = int(os.environ.get("PORT", 10000))
DATA_FILE = "bot_data.json"

EMOJI = {
    "premium": "💎", "deal": "💰", "rate": "📈", "fee": "💵",
    "total": "✅", "chart": "📊", "calculator": "🧩", "welcome": "🚀",
    "user": "👤", "id": "🆔", "admin": "👑", "status": "🏆",
    "warning": "🔴", "online": "🟢", "pointer": "👉",
    "transaction": "🛍", "error": "❌", "escrow": "💼",
}
CUSTOM_ID = {
    "premium": "5427168083074628963", "deal": "4958926882994127612",
    "rate": "5244837092042750681", "fee": "4956601935592424315",
    "total": "6087133294648890399", "chart": "5870930636742595124",
    "calculator": "4958903389523018769", "welcome": "6309917577619445523",
    "user": "5870994129244131212", "id": "5341715473882955310",
    "admin": "6089003761496232797", "status": "5413566144986503832",
    "warning": "5411225014148014586", "online": "5416081784641168838",
    "pointer": "5416117059207572332", "transaction": "6086778246882399112",
    "error": "5210952531676504517", "escrow": "6089140105233044310",
}

JOIN_LINK_DEFAULT = "https://t.me/+USknA02mBMYxZGY1"

def style(text: str) -> str:
    out = []
    for ch in text:
        if 'A' <= ch <= 'Z':
            out.append(chr(0x1D608 + (ord(ch) - ord('A'))))
        elif 'a' <= ch <= 'z':
            out.append(chr(0x1D622 + (ord(ch) - ord('a'))))
        elif '0' <= ch <= '9':
            out.append(chr(0x1D7E2 + (ord(ch) - ord('0'))))
        else:
            out.append(ch)
    return "".join(out)

def u16len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2

def fmt(n: float) -> str:
    return str(int(n)) if n == int(n) else f"{n:.2f}"

def calc_fee(amount: float) -> float:
    if amount < 200: return 10.0
    if amount <= 499: return 20.0
    if amount <= 2000: return round(amount * 0.04, 2)
    if amount <= 3000: return round(amount * 0.035, 2)
    return round(amount * 0.03, 2)

def fee_slab(amount: float):
    """Returns (emoji_key, slab label, rate text) so each fee slab shows its own premium emoji."""
    if amount < 200:    return "online",      "Below ₹200",         "Flat ₹10"
    if amount <= 499:   return "transaction", "₹200 - ₹499",   "Flat ₹20"
    if amount <= 2000:  return "chart",       "₹500 - ₹2000",  "4%"
    if amount <= 3000:  return "status",      "₹2001 - ₹3000", "3.5%"
    return "admin", "Above ₹3000", "3%"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE) as f:
            d = json.load(f)
    else:
        d = {}
    d.setdefault("owner_id", None)
    d.setdefault("join_link", JOIN_LINK_DEFAULT)
    d.setdefault("keywords", {})
    d.setdefault("admins", [])
    return d

def save_data(d):
    with open(DATA_FILE, "w") as f:
        json.dump(d, f)

data = load_data()
pending = {}   # uid -> {"step": ..., ...} for multi-step owner flows

def is_owner(uid):
    return data["owner_id"] is not None and uid == data["owner_id"]

def is_admin(uid):
    return is_owner(uid) or uid in data["admins"]

class Builder:
    def __init__(self):
        self.text = ""
        self.entities = []
        self.offset = 0

    def add(self, piece, emoji_key=None):
        if emoji_key:
            self.entities.append(MessageEntity(
                type=MessageEntity.CUSTOM_EMOJI,
                offset=self.offset, length=u16len(EMOJI[emoji_key]),
                custom_emoji_id=CUSTOM_ID[emoji_key]))
        self.text += piece
        self.offset += u16len(piece)
        return self

    def quote(self, start=0):
        self.entities.append(MessageEntity(
            type=MessageEntity.BLOCKQUOTE, offset=start, length=self.offset - start))
        return self

# ---------- /fee ----------
def build_fee(amount, fee, total):
    slab_key, slab_label, rate_text = fee_slab(amount)
    b = Builder()
    b.add(EMOJI["premium"], "premium").add(" " + style("RIZZ GC FEE") + "\n\n")
    b.add(EMOJI["deal"], "deal").add(f" {style('Deal Amount')} : \u20b9{style(fmt(amount))}\n\n")
    b.add(EMOJI[slab_key], slab_key).add(f" {style('Fee Slab')} : {style(slab_label)}\n\n")
    b.add(EMOJI["rate"], "rate").add(f" {style('Fee Rate')} : {style(rate_text)}\n\n")
    b.add(EMOJI["fee"], "fee").add(f" {style('Fee Charged')} : \u20b9{style(fmt(fee))}\n\n")
    b.add(EMOJI["total"], "total").add(f" {style('Total To Pay')} : \u20b9{style(fmt(total))}\n\n")
    b.add(EMOJI["escrow"], "escrow").add(" " + style("Deal Always With Rizz Escrow"))
    b.quote()
    return b.text, b.entities

async def fee_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        b = Builder()
        b.add(EMOJI["premium"], "premium").add(" " + style("RIZZ GC FEE") + "\n\n")
        b.add(EMOJI["calculator"], "calculator").add(f" {style('Usage')} : /fee <amount>")
        b.quote()
        await update.message.reply_text(b.text, entities=b.entities)
        return
    try:
        amount = float(ctx.args[0].replace(",", ""))
        if amount <= 0: raise ValueError
    except ValueError:
        b = Builder()
        b.add(EMOJI["error"], "error").add(" " + style("Invalid amount. Use /fee <amount>"))
        b.quote()
        await update.message.reply_text(b.text, entities=b.entities)
        return
    fee = calc_fee(amount)
    total = round(amount + fee, 2)
    text, entities = build_fee(amount, fee, total)
    await update.message.reply_text(text, entities=entities)

# ---------- /start ----------
async def start_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if data["owner_id"] is None:
        data["owner_id"] = uid
        save_data(data)
    b = Builder()
    b.add(EMOJI["welcome"], "welcome").add(" " + style("Welcome To Rizz Fee Bot") + "\n\n")
    b.add(EMOJI["calculator"], "calculator").add(" " + style("Use /fee <amount> to check charges"))
    b.quote()
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(style("Join Rizz GC"), url=data["join_link"])]])
    await update.message.reply_text(b.text, entities=b.entities, reply_markup=kb)

# ---------- /owner panel ----------
async def owner_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_owner(uid):
        await update.message.reply_text(style("Only the owner can access this panel."))
        return
    b = Builder()
    b.add(EMOJI["admin"], "admin").add(" " + style("Owner Panel") + "\n\n")
    b.add(EMOJI["status"], "status").add(" " + style("Manage your UPI QR keywords and admins below"))
    b.quote()
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(style("Add UPI QR"), callback_data="panel_add")],
        [InlineKeyboardButton(style("Remove QR"), callback_data="panel_remove")],
        [InlineKeyboardButton(style("Add Admin"), callback_data="panel_addadmin")],
    ])
    await update.message.reply_text(b.text, entities=b.entities, reply_markup=kb)

async def panel_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    uid = q.from_user.id
    await q.answer()
    if not is_owner(uid):
        await q.edit_message_text(style("Only the owner can do this."))
        return

    if q.data == "panel_add":
        pending[uid] = {"step": "upi"}
        await q.edit_message_text(style("Send the UPI ID you want to add.") + "\n(example: name@bank)")

    elif q.data == "panel_remove":
        if not data["keywords"]:
            await q.edit_message_text(style("No keywords added yet."))
            return
        rows = [[InlineKeyboardButton("/" + kw, callback_data="del_" + kw)]
                for kw in data["keywords"]]
        await q.edit_message_text(style("Select a keyword to remove:"),
                                   reply_markup=InlineKeyboardMarkup(rows))

    elif q.data == "panel_addadmin":
        pending[uid] = {"step": "admin_id"}
        await q.edit_message_text(style("Send the Telegram user ID to make admin.") +
                                   "\n" + style("They can get their ID from @userinfobot"))

    elif q.data.startswith("del_"):
        kw = q.data[4:]
        if kw in data["keywords"]:
            del data["keywords"][kw]
            save_data(data)
            await q.edit_message_text(style(f"/{kw} removed successfully."))
        else:
            await q.edit_message_text(style("That keyword no longer exists."))

# ---------- Owner text replies (multi-step flows) ----------
async def owner_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in pending:
        return
    step = pending[uid]["step"]
    text = (update.message.text or "").strip()

    if step == "upi":
        pending[uid]["upi"] = text
        pending[uid]["step"] = "holder"
        await update.message.reply_text(style("Enter the account holder name."))

    elif step == "holder":
        pending[uid]["holder"] = text
        pending[uid]["step"] = "keyword"
        await update.message.reply_text(style("Send your keyword (without /)") + "\nexample: titanxpay")

    elif step == "keyword":
        kw = text.lstrip("/").lower().strip()
        if not kw.isalnum():
            await update.message.reply_text(style("Keyword must be letters/numbers only. Try again."))
            return
        data["keywords"][kw] = {"upi": pending[uid]["upi"], "holder": pending[uid]["holder"]}
        save_data(data)
        del pending[uid]
        await update.message.reply_text(style(f"Keyword /{kw} set successfully. Use /{kw} <amount> anywhere."))

    elif step == "admin_id":
        if not text.isdigit():
            await update.message.reply_text(style("Invalid ID. Send a numeric Telegram user ID."))
            return
        new_admin = int(text)
        if new_admin not in data["admins"]:
            data["admins"].append(new_admin)
            save_data(data)
        del pending[uid]
        await update.message.reply_text(style(f"User {new_admin} is now an admin and can generate QR codes."))

# ---------- Dynamic /keyword <amount> -> generate QR ----------
async def dynamic_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    if not text.startswith("/"):
        return
    parts = text[1:].split()
    if not parts:
        return
    kw = parts[0].split("@")[0].lower()
    if kw not in data["keywords"]:
        return   # not a registered keyword, ignore silently

    uid = update.effective_user.id
    if not is_admin(uid):
        await update.message.reply_text(style("Only the owner or admins can generate payment QR codes."))
        return

    info = data["keywords"][kw]
    amount = None
    if len(parts) > 1:
        try:
            amount = float(parts[1].replace(",", ""))
            if amount <= 0: raise ValueError
        except ValueError:
            await update.message.reply_text(style("Invalid amount. Example: /") + kw + " 99")
            return

    link = f"upi://pay?pa={info['upi']}&pn={info['holder'].replace(' ', '%20')}&cu=INR"
    if amount is not None:
        link += f"&am={amount:.2f}"

    img = qrcode.make(link)
    bio = io.BytesIO()
    img.save(bio, "PNG")
    bio.seek(0)

    b = Builder()
    b.add(EMOJI["premium"], "premium").add(" " + style("RIZZ ESCROW PAYMENT") + "\n\n")
    if amount is not None:
        b.add(EMOJI["deal"], "deal").add(f" {style('Amount')} : \u20b9{style(fmt(amount))}\n\n")
    b.add(EMOJI["user"], "user").add(f" {style('Holder Name')} : {style(info['holder'])}\n\n")
    b.add(EMOJI["id"], "id").add(f" {style('UPI ID')} : {info['upi']}\n\n")
    b.add(EMOJI["transaction"], "transaction").add(" " + style("After pay send screenshot") + "\n\n")
    b.add(EMOJI["warning"], "warning").add(" " + style("Don't pay anyone in DM, they are trying to scam you") + "\n\n")
    b.add(EMOJI["error"], "error").add(" " + style("Be careful guys"))
    b.quote()

    await update.message.reply_photo(photo=bio, caption=b.text, caption_entities=b.entities)

# ---------- Flask keepalive ----------
web = Flask(__name__)

@web.get("/health")
def health():
    return {"status": "ok"}

def run_flask():
    web.run(host="0.0.0.0", port=PORT)

def run_bot():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("owner", owner_cmd))
    app.add_handler(CommandHandler("fee", fee_cmd))
    app.add_handler(CallbackQueryHandler(panel_cb, pattern="^panel_|^del_"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, owner_text))
    app.add_handler(MessageHandler(filters.COMMAND, dynamic_cmd), group=1)
    app.run_polling(drop_pending_updates=True, close_loop=False)

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    run_bot()
