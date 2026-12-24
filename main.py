import os, asyncio, logging, sqlite3
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

load_dotenv()
TOKEN=os.getenv("BOT_TOKEN","").strip()
ADMIN_IDS={int(x) for x in os.getenv("ADMIN_IDS","").split(",") if x.strip().isdigit()}
DB=os.getenv("DATABASE_PATH","panellxx.db")
CHANNELS=[x.strip() for x in os.getenv("REQUIRED_CHANNELS","").split(",") if x.strip()]
CURRENCY=os.getenv("CURRENCY","MAD")

logging.basicConfig(level=logging.INFO)
bot=Bot(TOKEN)
dp=Dispatcher()

def db():
    con=sqlite3.connect(DB)
    con.row_factory=sqlite3.Row
    return con

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, days INTEGER UNIQUE, price REAL NOT NULL, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS keys(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL, key_text TEXT NOT NULL UNIQUE, sold INTEGER DEFAULT 0, order_id INTEGER);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, product_id INTEGER NOT NULL, status TEXT DEFAULT 'pending', proof_file_id TEXT, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT, joined_at TEXT NOT NULL, blocked INTEGER DEFAULT 0);
        """)
        for days in (7,10,15,30):
            c.execute("INSERT OR IGNORE INTO products(days,price) VALUES(?,?)",(days,0))

def is_admin(uid): return uid in ADMIN_IDS
def money(v): return f"{v:g} {CURRENCY}"

async def subscribed(uid):
    if not CHANNELS: return True
    for ch in CHANNELS:
        try:
            m=await bot.get_chat_member(ch,uid)
            if m.status in ("left","kicked"): return False
        except Exception:
            return False
    return True

def home_kb(admin=False):
    b=InlineKeyboardBuilder()
    b.button(text="🛍️ المتجر",callback_data="shop")
    b.button(text="📦 طلباتي",callback_data="orders")
    b.button(text="🆘 الدعم",callback_data="support")
    if admin: b.button(text="⚙️ لوحة الإدارة",callback_data="admin")
    b.adjust(1,2,1)
    return b.as_markup()

def sub_kb():
    b=InlineKeyboardBuilder()
    for ch in CHANNELS:
        url=ch if ch.startswith("https://") else "https://t.me/"+ch.lstrip("@")
        b.button(text="📢 اشترك في القناة",url=url)
    b.button(text="✅ تحقق من الاشتراك",callback_data="checksub")
    b.adjust(1)
    return b.as_markup()

@dp.message(CommandStart())
async def start(m:Message):
    with db() as c:
        c.execute("INSERT OR REPLACE INTO users(user_id,username,joined_at,blocked) VALUES(?,?,?,0)",
                  (m.from_user.id,m.from_user.username,datetime.now(timezone.utc).isoformat()))
    if not await subscribed(m.from_user.id):
        await m.answer("مرحبا بك في PANELLXX!\nخاصك تشترك فالقنوات التالية قبل استعمال المتجر:",reply_markup=sub_kb())
        return
    await m.answer("مرحبا بك في PANELLXX 🖤\nاختار الخدمة من القائمة:",reply_markup=home_kb(is_admin(m.from_user.id)))

@dp.callback_query(F.data=="checksub")
async def checksub(q:CallbackQuery):
    if await subscribed(q.from_user.id):
        await q.message.edit_text("تم التحقق من الاشتراك ✅",reply_markup=home_kb(is_admin(q.from_user.id)))
    else:
        await q.answer("مازال خاصك تشترك في جميع القنوات.",show_alert=True)

@dp.callback_query(F.data=="shop")
async def shop(q:CallbackQuery):
    if not await subscribed(q.from_user.id):
        await q.message.edit_text("الاشتراك إجباري قبل دخول المتجر.",reply_markup=sub_kb()); return
    with db() as c: products=c.execute("SELECT * FROM products WHERE active=1 ORDER BY days").fetchall()
    b=InlineKeyboardBuilder()
    for p in products:
        with db() as c: stock=c.execute("SELECT COUNT(*) n FROM keys WHERE product_id=? AND sold=0",(p["id"],)).fetchone()["n"]
        b.button(text=f'{p["days"]} يوم — {money(p["price"])} (متوفر: {stock})',callback_data=f'buy:{p["id"]}')
    b.button(text="⬅️ الرئيسية",callback_data="home"); b.adjust(1)
    await q.message.edit_text("🛍️ متجر PANELLXX\nاختار مدة المفتاح:",reply_markup=b.as_markup())

@dp.callback_query(F.data.startswith("buy:"))
async def buy(q:CallbackQuery):
    if not await subscribed(q.from_user.id):
        await q.answer("خاصك الاشتراك أولا.",show_alert=True); return
    pid=int(q.data.split(":")[1])
    with db() as c:
        p=c.execute("SELECT * FROM products WHERE id=? AND active=1",(pid,)).fetchone()
        stock=c.execute("SELECT COUNT(*) n FROM keys WHERE product_id=? AND sold=0",(pid,)).fetchone()["n"]
        if not p or not stock:
            await q.answer("هاد المدة غير متوفرة حاليا.",show_alert=True); return
        cur=c.execute("INSERT INTO orders(user_id,product_id,created_at) VALUES(?,?,?)",
                      (q.from_user.id,pid,datetime.now(timezone.utc).isoformat()))
        oid=cur.lastrowid
    b=InlineKeyboardBuilder()
    b.button(text="📨 إرسال إثبات الأداء",callback_data=f"proof:{oid}")
    b.button(text="⬅️ المتجر",callback_data="shop"); b.adjust(1)
    await q.message.edit_text(f"طلبك رقم #{oid}\nالمدة: {p['days']} يوم\nالثمن: {money(p['price'])}\n\nأرسل إثبات الأداء عبر الزر التالي. لا ترسل معلومات بنكية حساسة.",reply_markup=b.as_markup())

@dp.callback_query(F.data.startswith("proof:"))
async def proof_prompt(q:CallbackQuery):
    oid=int(q.data.split(":")[1])
    with db() as c:
        o=c.execute("SELECT * FROM orders WHERE id=? AND user_id=? AND status='pending'",(oid,q.from_user.id)).fetchone()
    if not o:
        await q.answer("الطلب غير موجود أو تمت معالجته.",show_alert=True); return
    await q.message.answer(f"صيفط دابا صورة إثبات الأداء للطلب #{oid}.")
    await q.answer()

@dp.message(F.photo)
async def proof_photo(m:Message):
    with db() as c:
        o=c.execute("SELECT * FROM orders WHERE user_id=? AND status='pending' ORDER BY id DESC LIMIT 1",(m.from_user.id,)).fetchone()
        if not o: return
        c.execute("UPDATE orders SET proof_file_id=? WHERE id=?",(m.photo[-1].file_id,o["id"]))
    for aid in ADMIN_IDS:
        b=InlineKeyboardBuilder()
        b.button(text="✅ تأكيد وتسليم المفتاح",callback_data=f"approve:{o['id']}")
        b.button(text="❌ رفض الإثبات",callback_data=f"reject:{o['id']}")
        await bot.send_photo(aid,m.photo[-1].file_id,caption=f"إثبات أداء — طلب #{o['id']} من {m.from_user.id}",reply_markup=b.as_markup())
    await m.answer("توصلنا بإثبات الأداء. غادي تتم مراجعته من الإدارة.")

@dp.callback_query(F.data.startswith("approve:"))
async def approve(q:CallbackQuery):
    if not is_admin(q.from_user.id): await q.answer("غير مسموح.",show_alert=True); return
    oid=int(q.data.split(":")[1])
    with db() as c:
        o=c.execute("SELECT * FROM orders WHERE id=? AND status='pending' AND proof_file_id IS NOT NULL",(oid,)).fetchone()
        if not o: await q.answer("الطلب غير متاح.",show_alert=True); return
        k=c.execute("SELECT * FROM keys WHERE product_id=? AND sold=0 ORDER BY id LIMIT 1",(o["product_id"],)).fetchone()
        if not k: await q.answer("المخزون سالا.",show_alert=True); return
        c.execute("UPDATE keys SET sold=1,order_id=? WHERE id=?",(oid,k["id"]))
        c.execute("UPDATE orders SET status='paid' WHERE id=?",(oid,))
    await bot.send_message(o["user_id"],f"تم تأكيد طلبك #{oid} ✅\nهذا هو المفتاح ديالك:\n`{k['key_text']}`\nاحتافظ به في مكان آمن.",parse_mode="Markdown")
    await q.message.edit_caption((q.message.caption or "")+"\n\nتم التأكيد والتسليم ✅")
    await q.answer("تم تسليم المفتاح.")

@dp.callback_query(F.data.startswith("reject:"))
async def reject(q:CallbackQuery):
    if not is_admin(q.from_user.id): await q.answer("غير مسموح.",show_alert=True); return
    oid=int(q.data.split(":")[1])
    with db() as c:
        o=c.execute("SELECT user_id FROM orders WHERE id=? AND status='pending'",(oid,)).fetchone()
        if not o: await q.answer("الطلب غير متاح."); return
        c.execute("UPDATE orders SET status='rejected' WHERE id=?",(oid,))
    await bot.send_message(o["user_id"],f"تم رفض إثبات الأداء للطلب #{oid}. تواصل مع الدعم إذا كان هناك خطأ.")
    await q.message.edit_caption((q.message.caption or "")+"\n\nمرفوض ❌")
    await q.answer("تم الرفض.")

@dp.callback_query(F.data=="orders")
async def orders(q:CallbackQuery):
    with db() as c:
        rows=c.execute("SELECT o.id,o.status,p.days FROM orders o JOIN products p ON p.id=o.product_id WHERE o.user_id=? ORDER BY o.id DESC LIMIT 10",(q.from_user.id,)).fetchall()
    txt="📦 طلباتك:\n"+("\n".join(f"#{r['id']} — {r['days']} يوم — {r['status']}" for r in rows) if rows else "ما عندك حتى طلب.")
    await q.message.edit_text(txt,reply_markup=home_kb(is_admin(q.from_user.id)))

@dp.callback_query(F.data=="support")
async def support(q:CallbackQuery):
    await q.message.edit_text("🆘 للدعم، راسل الإدارة عبر حساب الدعم المحدد في إعدادات البوت.",reply_markup=home_kb(is_admin(q.from_user.id)))

@dp.callback_query(F.data=="home")
async def home(q:CallbackQuery):
    await q.message.edit_text("PANELLXX 🖤\nاختار من القائمة:",reply_markup=home_kb(is_admin(q.from_user.id)))

@dp.callback_query(F.data=="admin")
async def admin(q:CallbackQuery):
    if not is_admin(q.from_user.id): await q.answer("غير مسموح.",show_alert=True); return
    b=InlineKeyboardBuilder()
    b.button(text="💰 تغيير الثمن",callback_data="prices")
    b.button(text="📥 إضافة مفاتيح",callback_data="addhelp")
    b.button(text="📊 الإحصائيات",callback_data="stats")
    b.button(text="📋 الطلبات المعلقة",callback_data="pending")
    b.button(text="⬅️ الرئيسية",callback_data="home"); b.adjust(1)
    await q.message.edit_text("⚙️ لوحة إدارة PANELLXX",reply_markup=b.as_markup())

@dp.callback_query(F.data=="prices")
async def prices(q:CallbackQuery):
    if not is_admin(q.from_user.id): return
    with db() as c: ps=c.execute("SELECT * FROM products ORDER BY days").fetchall()
    b=InlineKeyboardBuilder()
    for p in ps: b.button(text=f"{p['days']} يوم — {money(p['price'])}",callback_data=f"setprice:{p['id']}")
    b.adjust(1)
    await q.message.edit_text("اختار المدة لتغيير ثمنها. ثم أرسل الثمن في رسالة منفصلة.",reply_markup=b.as_markup())

@dp.callback_query(F.data.startswith("setprice:"))
async def setprice(q:CallbackQuery):
    if not is_admin(q.from_user.id): return
    pid=int(q.data.split(":")[1])
    # Store pending admin operation in a lightweight local state table.
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS admin_state(user_id INTEGER PRIMARY KEY, action TEXT)")
        c.execute("INSERT OR REPLACE INTO admin_state VALUES(?,?)",(q.from_user.id,f"price:{pid}"))
    await q.message.answer("أرسل الثمن بالأرقام فقط (مثال: 50).")

@dp.message(F.text)
async def admin_text(m:Message):
    if not is_admin(m.from_user.id): return
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS admin_state(user_id INTEGER PRIMARY KEY, action TEXT)")
        s=c.execute("SELECT action FROM admin_state WHERE user_id=?",(m.from_user.id,)).fetchone()
        if not s: return
        action=s["action"]
        if action.startswith("price:"):
            try: price=float(m.text.replace(",",".")); assert price>=0
            except: await m.answer("دخل ثمن صحيح بالأرقام."); return
            pid=int(action.split(":")[1])
            c.execute("UPDATE products SET price=? WHERE id=?",(price,pid))
            c.execute("DELETE FROM admin_state WHERE user_id=?",(m.from_user.id,))
            await m.answer("تم تحديث الثمن ✅")
        elif action.startswith("keys:"):
            pid=int(action.split(":")[1])
            keys=[x.strip() for x in m.text.splitlines() if x.strip()]
            added=0
            for key in keys:
                try: c.execute("INSERT INTO keys(product_id,key_text) VALUES(?,?)",(pid,key)); added+=1
                except sqlite3.IntegrityError: pass
            c.execute("DELETE FROM admin_state WHERE user_id=?",(m.from_user.id,))
            await m.answer(f"تضافو {added} مفاتيح للمخزون ✅")

@dp.callback_query(F.data=="addhelp")
async def addhelp(q:CallbackQuery):
    if not is_admin(q.from_user.id): return
    with db() as c: ps=c.execute("SELECT * FROM products ORDER BY days").fetchall()
    b=InlineKeyboardBuilder()
    for p in ps: b.button(text=f"{p['days']} يوم",callback_data=f"addkeys:{p['id']}")
    b.adjust(2)
    await q.message.edit_text("اختار مدة المفاتيح اللي بغيتي تزيد:",reply_markup=b.as_markup())

@dp.callback_query(F.data.startswith("addkeys:"))
async def addkeys(q:CallbackQuery):
    if not is_admin(q.from_user.id): return
    pid=int(q.data.split(":")[1])
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS admin_state(user_id INTEGER PRIMARY KEY, action TEXT)")
        c.execute("INSERT OR REPLACE INTO admin_state VALUES(?,?)",(q.from_user.id,f"keys:{pid}"))
    await q.message.answer("صيفط المفاتيح، كل مفتاح فسطـر بوحدو.")

@dp.callback_query(F.data=="stats")
async def stats(q:CallbackQuery):
    if not is_admin(q.from_user.id): return
    with db() as c:
        u=c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        sold=c.execute("SELECT COUNT(*) n FROM keys WHERE sold=1").fetchone()["n"]
        stock=c.execute("SELECT COUNT(*) n FROM keys WHERE sold=0").fetchone()["n"]
        ordersn=c.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"]
    await q.message.edit_text(f"📊 الإحصائيات\nالمستخدمون: {u}\nالمفاتيح المباعة: {sold}\nالمخزون: {stock}\nالطلبات: {ordersn}",reply_markup=home_kb(True))

@dp.callback_query(F.data=="pending")
async def pending(q:CallbackQuery):
    if not is_admin(q.from_user.id): return
    with db() as c:
        rows=c.execute("SELECT id,user_id FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 15").fetchall()
    await q.message.edit_text("الطلبات المعلقة:\n"+("\n".join(f"#{r['id']} — المستخدم {r['user_id']}" for r in rows) if rows else "لا توجد طلبات معلقة."),reply_markup=home_kb(True))

async def main():
    if not TOKEN: raise RuntimeError("ضع BOT_TOKEN في ملف .env")
    init_db()
    await dp.start_polling(bot)

if __name__=="__main__":
    asyncio.run(main())
