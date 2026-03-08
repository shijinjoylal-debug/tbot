import os
from dotenv import load_dotenv
import ccxt
import pandas as pd
import ta
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import pymongo
from pymongo import MongoClient

# Load environment variables
load_dotenv()

# ================= TELEGRAM CONFIG =================
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID_RAW = os.getenv("ADMIN_ID")
ADMIN_ID = int(ADMIN_ID_RAW) if ADMIN_ID_RAW else None
ADMIN_IDS = [ADMIN_ID] if ADMIN_ID else []
# ==================================================


# ==================================================

# ================= DATABASE CONFIG =================
MONGO_URI = "mongodb+srv://shijinjoylal_db_user:VEPqESmV4de4rxKC@cluster0.rx89ity.mongodb.net/crownship?appName=Cluster0"
client = MongoClient(MONGO_URI)
db = client["crownship"]
users_collection = db["approved_users"]
# ===================================================

# ================= SUPPORTED SYMBOLS =================
SYMBOL_MAP = {
    "BTC": "BTC/USDT",
    "ETH": "ETH/USDT",
    "SOL": "SOL/USDT",
    "BNB": "BNB/USDT",
    "XRP": "XRP/USDT"
}
# ====================================================

def cap_probability(p):
    return min(max(p, 5), 95)

def is_approved(user_id):
    if user_id in ADMIN_IDS:
        return True
    return users_collection.find_one({"user_id": user_id}) is not None

# ================= BTC CONTEXT =================
def get_btc_trend(exchange):
    ohlcv = exchange.fetch_ohlcv("BTC/USDT", timeframe="1d", limit=50)
    df = pd.DataFrame(
        ohlcv, columns=["time","open","high","low","close","volume"]
    )

    df["EMA20"] = ta.trend.ema_indicator(df["close"], window=20)
    df["RSI"] = ta.momentum.rsi(df["close"], window=14)

    latest = df.iloc[-1]

    if latest["close"] > latest["EMA20"] and latest["RSI"] > 50:
        return "Bullish"
    elif latest["close"] < latest["EMA20"] and latest["RSI"] < 50:
        return "Bearish"
    else:
        return "Neutral"

# ================= SIGNAL ENGINE =================
def generate_signal(symbol_key):
    SYMBOL = SYMBOL_MAP[symbol_key]
    TIMEFRAME = "1d"
    LIMIT = 100

    exchange = ccxt.binance()

    btc_trend = get_btc_trend(exchange)

    ohlcv = exchange.fetch_ohlcv(SYMBOL, timeframe=TIMEFRAME, limit=LIMIT)
    df = pd.DataFrame(
        ohlcv, columns=["time","open","high","low","close","volume"]
    )

    df["EMA20"] = ta.trend.ema_indicator(df["close"], window=20)
    df["RSI"] = ta.momentum.rsi(df["close"], window=14)
    df["ATR"] = ta.volatility.average_true_range(
        df["high"], df["low"], df["close"], window=14
    )

    returns = df["close"].pct_change()

    latest = df.iloc[-1]
    prev = df.iloc[-2]

    bullish = 0
    bearish = 0

    if latest["RSI"] > 55:
        bullish += 1
    elif latest["RSI"] < 45:
        bearish += 1

    if latest["close"] > latest["EMA20"]:
        bullish += 1
    else:
        bearish += 1

    if latest["RSI"] > prev["RSI"]:
        bullish += 1
    else:
        bearish += 1

    total = bullish + bearish
    up_prob = cap_probability(round((bullish / total) * 100, 2))
    down_prob = cap_probability(round((bearish / total) * 100, 2))

    atr_pct = (latest["ATR"] / latest["close"]) * 100

    if atr_pct < 1.2:
        vol_regime = "Low (Chop Risk)"
    elif atr_pct < 2.5:
        vol_regime = "Normal"
    else:
        vol_regime = "High (Expansion)"

    if up_prob >= 65:
        bias = "Bullish"
    elif down_prob >= 65:
        bias = "Bearish"
    else:
        bias = "Neutral"

    action = "WAIT"
    confidence = "Low"

    if vol_regime != "Low (Chop Risk)":
        if bias == "Bullish":
            action = "BUY BIAS"
            confidence = "Moderate"
        elif bias == "Bearish":
            action = "SELL BIAS"
            confidence = "Moderate"

    # ===== BTC CONTEXT ADJUSTMENT (ALTS ONLY) =====
    if symbol_key != "BTC":
        if btc_trend == "Bearish" and bias == "Bullish":
            bias = "Bullish (Counter BTC)"
            confidence = "Low"
        elif btc_trend == "Bullish" and bias == "Bearish":
            bias = "Bearish (Against BTC)"
            confidence = "Low"

    reasons = [
        f"BTC Market Regime: {btc_trend}"
    ]

    if latest["close"] > latest["EMA20"]:
        reasons.append("Price above EMA → Uptrend")
    else:
        reasons.append("Price below EMA → Downtrend")

    if up_prob > down_prob:
        reasons.append("Historical pattern skew favors upside")
    else:
        reasons.append("Historical pattern skew favors downside")

    if returns[-5:].mean() > 0:
        reasons.append("Momentum favors upside")
    else:
        reasons.append("Momentum favors downside")

    reasons.append(f"Volatility regime: {vol_regime}")

    # ===== HISTORICAL BIAS =====
    hist_bull = 0
    hist_bear = 0

    for i in range(21, len(df)):
        row = df.iloc[i]
        prev_row = df.iloc[i - 1]

        b = 0
        br = 0

        if row["RSI"] > 55:
            b += 1
        elif row["RSI"] < 45:
            br += 1

        if row["close"] > row["EMA20"]:
            b += 1
        else:
            br += 1

        if row["RSI"] > prev_row["RSI"]:
            b += 1
        else:
            br += 1

        if b > br:
            hist_bull += 1
        else:
            hist_bear += 1

    hist_total = hist_bull + hist_bear
    hist_up = round((hist_bull / hist_total) * 100, 2)
    hist_down = round((hist_bear / hist_total) * 100, 2)

    message = (
        f"📊 {symbol_key} 1D MARKET BIAS\n\n"
        f"📈 Upside Bias   : {up_prob}%\n"
        f"📉 Downside Bias : {down_prob}%\n\n"
        f"BIAS        : {bias}\n"
        f"ACTIONABLE  : {action}\n"
        f"CONFIDENCE  : {confidence}\n\n"
        "🧠 MODEL CONTEXT:\n"
    )

    for r in reasons:
        message += f"• {r}\n"

    message += (
        "\n📊 HISTORICAL BIAS (Last 100 Days)\n"
        f"📈 Bullish Days : {hist_up}%\n"
        f"📉 Bearish Days : {hist_down}%\n\n"
    )

    return message

# ================= TELEGRAM HANDLERS =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if is_approved(user_id):
        await update.message.reply_text(
            "Welcome back to MarketForge 🤖\n\n"
            "Supported assets:\n"
            "BTC, ETH, SOL, BNB, XRP\n\n"
            "Type any symbol to get the market bias."
        )
    else:
        await update.message.reply_text(
            f"Welcome to MarketForge 🤖\n\n"
            f"Your User ID: `{user_id}`\n"
            "Status: ❌ NOT APPROVED\n\n"
            "Please send your User ID to an admin for approval."
        )

async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ Unauthorized. Admin only.")
        return

    if not context.args:
        await update.message.reply_text("Usage: /approve <user_id>")
        return

    try:
        target_id = int(context.args[0])
        if users_collection.find_one({"user_id": target_id}):
            await update.message.reply_text(f"User {target_id} is already approved.")
            return
        
        users_collection.insert_one({"user_id": target_id})
        await update.message.reply_text(f"✅ User {target_id} has been approved.")
    except ValueError:
        await update.message.reply_text("Invalid User ID format.")

async def disapprove(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ Unauthorized. Admin only.")
        return

    if not context.args:
        await update.message.reply_text("Usage: /disapprove <user_id>")
        return

    try:
        target_id = int(context.args[0])
        result = users_collection.delete_one({"user_id": target_id})
        if result.deleted_count > 0:
            await update.message.reply_text(f"❌ User {target_id} has been disapproved.")
        else:
            await update.message.reply_text(f"User {target_id} not found in approved list.")
    except ValueError:
        await update.message.reply_text("Invalid User ID format.")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_approved(user_id):
        await update.message.reply_text("🚨 Access Denied. You are not approved to use this bot.")
        return

    text = update.message.text.upper()

    if text in SYMBOL_MAP:
        # Since generate_signal is sync and does network calls, 
        # it's better to run it in a way that doesn't block the event loop, 
        # but for this scale, direct call is usually fine.
        # We'll keep it simple for now.
        signal_text = generate_signal(text)
        await update.message.reply_text(signal_text)
    else:
        await update.message.reply_text(
            "Unsupported symbol.\n\n"
            "Available: BTC, ETH, SOL, BNB, XRP"
        )

# ================= RUN BOT =================
if __name__ == "__main__":
    print("Starting bot...")
    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("approve", approve))
    application.add_handler(CommandHandler("disapprove", disapprove))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    application.run_polling()
