import os, threading
from flask import Flask
from telegram import Update, MessageEntity
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

BOT_TOKEN = os.environ["BOT_TOKEN"]
PORT = int(os.environ.get("PORT", 10000))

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

# Big/bold capital letters (Unicode Mathematical Bold)
BOLD_MAP = {
    'A':'𝗔','B':'𝗕','C':'𝗖','D':'𝗗','E':'𝗘','F':'𝗙','G':'𝗚','H':'𝗛','I':'𝗜','J':'𝗝',
    'K':'𝗞','L':'𝗟','M':'𝗠','N':'𝗡','O':'𝗢','P':'𝗣','Q':'𝗤','R':'𝗥','S':'𝗦','T':'𝗧',
    'U':'𝗨','V':'𝗩','W':'𝗪','X':'𝗫','Y':'𝗬','Z':'𝗭',' ':' '
}
def bold(text: str) -> str:
    return "".join(BOLD_MAP.get(ch.upper(), ch) for ch in text)

def u16len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2

def fmt(n: float) -> str:
    return str(int(n)) if n == int(n) else f"{n:.2f}"

def calc_fee(amount: float) -> float:
    if amount < 200:
        return 10.0
    if amount <= 499:
        return 20.0
    if amount <= 2000:
        return round(amount * 0.04, 2)
    if amount <= 3000:
        return round(amount * 0.035, 2)
    return round(amount * 0.03, 2)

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
    b.add(EMOJI["premium"], "premium").add(" " + bold("RIZZ GC FEE") + "\n\n")
    b.add(EMOJI["deal"], "deal").add(f" {bold('DEAL AMOUNT')} : \u20b9{fmt(amount)}\n")
    b.add(EMOJI["fee"], "fee").add(f" {bold('FEE CHARGED')} : \u20b9{fmt(fee)}\n")
    b.add(EMOJI["total"], "total").add(f" {bold('TOTAL TO PAY')} : \u20b9{fmt(total)}")
    b.quote()
    return b.text, b.entities

def build_usage():
    b = Builder()
    b.add(EMOJI["premium"], "premium").add(" " + bold("RIZZ GC FEE") + "\n\n")
    b.add(EMOJI["pointer"], "pointer").add(f" {bold('USAGE')} : /fee <amount>\n")
    b.add(EMOJI["calculator"], "calculator").add(f" {bold('EXAMPLE')} : /fee 100")
    b.quote()
    return b.text, b.entities

def build_error():
    b = Builder()
    b.add(EMOJI["premium"], "premium").add(" " + bold("RIZZ GC FEE") + "\n\n")
    b.add(EMOJI["error"], "error").add(f" {bold('INVALID AMOUNT')}. Use /fee <amount>")
    b.quote()
    return b.text, b.entities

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

async def start_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    b = Builder()
    b.add(EMOJI["welcome"], "welcome").add(" " + bold("RIZZ GC FEE") + "\n\n")
    b.add(EMOJI["calculator"], "calculator").add(" Use /fee <amount> to calculate escrow fee.")
    b.quote()
    await update.message.reply_text(b.text, entities=b.entities)

# ---------- Flask: keeps Render Web Service alive (port binding) ----------
web = Flask(__name__)

@web.get("/health")
def health():
    return {"status": "ok"}

def run_flask():
    web.run(host="0.0.0.0", port=PORT)

def run_bot():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("fee", fee_cmd))
    app.run_polling()

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    run_bot()
