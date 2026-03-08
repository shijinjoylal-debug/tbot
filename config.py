import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ================= CONFIGURATIONS =================
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID_RAW = os.getenv("ADMIN_ID")
ADMIN_ID = int(ADMIN_ID_RAW) if ADMIN_ID_RAW else None
MONGO_URI = os.getenv("MONGO_URI", "mongodb+srv://shijinjoylal_db_user:VEPqESmV4de4rxKC@cluster0.rx89ity.mongodb.net/crownship?appName=Cluster0")
# ==================================================
