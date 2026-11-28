import os, json, threading
from flask import Flask
from telegram import Update, MessageEntity, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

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

# ---------- Mathematical Sans-Serif Bold Italic (your requested style) ----------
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

# ---------- Persisted data: owner + join link ----------
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE) as f:
            return json.load(f)
    return {"owner_id": None, "join_link": None}

def save_data(d):
    with open(DATA_FILE, "w") as f:
        json.dump(d, f)

data = load_data()

# ---------- Message builder (text + custom emoji entities) ----------
class Builder:
    def __init__(self):
        self.text = ""
        self.entities = []
        self.offset = 0

    def add(self, piece, emoji_key=None):
        if emoji_key:
            self.entities.append(MessageEntity(
                type=MessageEntity.CUSTOM_EMOJI,
                offset=self.offset,
                length=u16len(EMOJI[emoji_key]),
                custom_emoji_id=CUSTOM_ID[emoji_key],
            ))
        self.text += piece
        self.offset += u16len(piece)
        return self

    def quote(self, start=0):
        self.entities.append(MessageEntity(
            type=MessageEntity.BLOCKQUOTE, offset=start, length=self.offset - start))
        return self

def build_result(amount, fee, total):
    b = Builder()
    b.add(EMOJI["premium"], "premium").add(" " + style("RIZZ GC FEE") + "\n\n")
    b.add(EMOJI["deal"], "deal").add(f" {style('Deal Amount')} : \u20b9{style(fmt(amount))}\n\n")
    b.add(EMOJI["fee"], "fee").add(f" {style('Fee Charged')} : \u20b9{style(fmt(fee))}\n\n")
    b.add(EMOJI["total"], "total").add(f" {style('Total To Pay')} : \u20b9{style(fmt(total))}")
    b.quote()
    return b.text, b.entities

def build_usage():
    b = Builder()
    b.add(EMOJI["premium"], "premium").add(" " + style("RIZZ GC FEE") + "\n\n")
    b.add(EMOJI["pointer"], "pointer").add(f" {style('Usage')} : /fee <amount>\n\n")
    b.add(EMOJI["calculator"], "calculator").add(f" {style('Example')} : /fee 100")
    b.quote()
    return b.text, b.entities

def build_error():
    b = Builder()
    b.add(EMOJI["premium"], "premium").add(" " + style("RIZZ GC FEE") + "\n\n")
    b.add(EMOJI["error"], "error").add(f" {style('Invalid amount')}. Use /fee <amount>")
    b.quote()
    return b.text, b.entities

def build_welcome():
    b = Builder()
    b.add(EMOJI["welcome"], "welcome").add(" " + style("Welcome To Rizz Fee Bot") + "\n\n")
    b.add(EMOJI["calculator"], "calculator").add(" " + style("Use /fee <amount> to check charges"))
    b.quote()
    return b.text, b.entities

# ---------- Handlers ----------
async def start_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    global data
    uid = update.effective_user.id
    if data["owner_id"] is None:
        data["owner_id"] = uid
        save_data(data)

    text, entities = build_welcome()
    kb = None
    if data["join_link"]:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(style("Join Rizz GC"), url=data["join_link"])]])
    await update.message.reply_text(text, entities=entities, reply_markup=kb)

async def setlink_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    global data
    uid = update.effective_user.id
    if data["owner_id"] != uid:
        await update.message.reply_text(style("Only the owner can set the join link."))
        return
    if not ctx.args:
        await update.message.reply_text(style("Usage: /setlink <telegram_group_link>"))
        return
    data["join_link"] = ctx.args[0]
    save_data(data)
    await update.message.reply_text(style("Join link updated successfully."))

async def fee_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        text, entities = build_usage()
        await update.message.reply_text(text, entities=entities)
        return
    try:
        amount = float(ctx.args[0].replace(",", ""))
        if amount <= 0:
            raise ValueError
    except ValueError:
        text, entities = build_error()
        await update.message.reply_text(text, entities=entities)
        return
    fee = calc_fee(amount)
    total = round(amount + fee, 2)
    text, entities = build_result(amount, fee, total)
    await update.message.reply_text(text, entities=entities)

# ---------- Flask: keeps Render Web Service port bound ----------
web = Flask(__name__)

@web.get("/health")
def health():
    return {"status": "ok"}

def run_flask():
    web.run(host="0.0.0.0", port=PORT)

def run_bot():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("setlink", setlink_cmd))
    app.add_handler(CommandHandler("fee", fee_cmd))
    # drop_pending_updates clears any stuck backlog from a previous conflicting instance
    app.run_polling(drop_pending_updates=True, close_loop=False)

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    run_bot()
