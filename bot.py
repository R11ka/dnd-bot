import telebot
import json
import os
import random
import re
from telebot import types

BOT_TOKEN = "8310373275:AAEwJ2r4X22Au0bsW9b19IuLNIxY7knfdRE"
MASTER_ID = 7875497705
DATA_FILE = "data.json"

bot = telebot.TeleBot(BOT_TOKEN)

DEFAULT_RACES = ["Люди", "Эльфы", "Дворфы", "Гномы", "Полуэльфы", "Полуорки", "Тифлинги", "Гоблины", "Феи"]

# ─── DATA LAYER ───────────────────────────────────────────────────────────────
# Structure:
# {
#   "players": { "chat_id": { "user_id": {...} } },
#   "items":   { "item_name": {...} },
#   "npcs":    { "npc_name": {...} },
#   "chats":   { "chat_id": {"title": "...", "type": "..."} }
# }

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
            d.setdefault("players", {})
            d.setdefault("items", {})
            d.setdefault("npcs", {})
            d.setdefault("chats", {})
            d.setdefault("races", list(DEFAULT_RACES))
            d.setdefault("chat_settings", {})
            return d
    return {"players": {}, "items": {}, "npcs": {}, "chats": {},
            "races": list(DEFAULT_RACES), "chat_settings": {}}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_player(data, chat_id, user_id):
    return data["players"].get(str(chat_id), {}).get(str(user_id))

def set_player(data, chat_id, user_id, player):
    data["players"].setdefault(str(chat_id), {})[str(user_id)] = player
    save_data(data)

def record_chat(data, msg):
    cid = str(msg.chat.id)
    ctype = msg.chat.type
    if ctype == "private":
        title = "Личка с ботом"
    else:
        title = msg.chat.title or f"Чат {cid}"
    data["chats"][cid] = {"title": title, "type": ctype}

def find_user_by_username(data, chat_id, username):
    username = username.lstrip("@").lower()
    chat_players = data["players"].get(str(chat_id), {})
    for uid, p in chat_players.items():
        if p.get("telegram_username", "").lower() == username:
            return uid, p
    return None, None

# ─── STATS ────────────────────────────────────────────────────────────────────

STAT_NAMES = ["сила", "ловкость", "телосложение", "интеллект", "мудрость"]
STAT_KEYS = {
    "сила": "strength",
    "ловкость": "dexterity",
    "телосложение": "constitution",
    "интеллект": "intelligence",
    "мудрость": "wisdom",
}
STAT_RU = {v: k for k, v in STAT_KEYS.items()}
STAT_EMOJIS = {
    "strength": "💪",
    "dexterity": "🦶",
    "constitution": "🫀",
    "intelligence": "🧠",
    "wisdom": "🌿",
}

def get_races(data):
    return data.get("races", list(DEFAULT_RACES))

# ─── HELPERS ──────────────────────────────────────────────────────────────────

def modifier(score):
    return (score - 10) // 2

def mod_str(score):
    m = modifier(score)
    return f"+{m}" if m >= 0 else str(m)

def roll(sides):
    return random.randint(1, sides)

def roll_dice(count, sides, bonus=0):
    rolls = [roll(sides) for _ in range(count)]
    total = sum(rolls) + bonus
    roll_str = "+".join(str(r) for r in rolls)
    if bonus > 0:
        roll_str += f"+{bonus}"
    elif bonus < 0:
        roll_str += str(bonus)
    return total, roll_str

def parse_dice(formula):
    m = re.fullmatch(r"(\d+)d(\d+)([+-]\d+)?", formula.lower().strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3)) if m.group(3) else 0

def proficiency_bonus(level):
    return 3 if level >= 5 else 2

def xp_threshold(level):
    return {1: 0, 2: 300, 3: 900, 4: 2700, 5: 6500}.get(level, 999999)

def current_level_from_xp(xp):
    level = 1
    for lvl in [5, 4, 3, 2]:
        if xp >= xp_threshold(lvl):
            level = lvl
            break
    return level

def get_buffed_stat(player, stat_key):
    base = player["stats"].get(stat_key, 10)
    for buff in player.get("buffs", {}).values():
        if buff["stat"] == stat_key:
            base += buff["value"]
    return base

def make_character(name, race, stats_values):
    con_mod = modifier(stats_values[2])
    wis_mod = modifier(stats_values[4])
    hp_max = 10 + con_mod
    return {
        "name": name,
        "race": race,
        "level": 1,
        "xp": 0,
        "hp_current": hp_max,
        "hp_max": hp_max,
        "armor_class": 10,
        "passive_perception": 10 + wis_mod,
        "stats": {
            "strength": stats_values[0],
            "dexterity": stats_values[1],
            "constitution": stats_values[2],
            "intelligence": stats_values[3],
            "wisdom": stats_values[4],
        },
        "inventory": {},
        "buffs": {},
        "gold": 0,
        "telegram_username": "",
    }

def profile_text(player, label=None, money_enabled=False):
    stats = player["stats"]
    buffs = player.get("buffs", {})
    prof = proficiency_bonus(player["level"])
    race = player.get("race", "—")
    header = f"📋 <b>Персонаж{': ' + label if label else ''}</b>\n"
    lines = [
        header,
        f"👤 <b>Имя:</b> {player['name']} ({race})",
        f"⭐ <b>Уровень:</b> {player['level']}",
        f"✨ <b>Опыт:</b> {player['xp']}",
        f"❤️ <b>HP:</b> {player['hp_current']}/{player['hp_max']}",
        f"🛡️ <b>КД:</b> {player['armor_class']}",
        f"👁️ <b>Пассивная внимательность:</b> {player['passive_perception']}",
        f"📊 <b>Бонус мастерства:</b> +{prof}",
        "",
        "<b>── Характеристики ──</b>",
    ]
    for key in ["strength", "dexterity", "constitution", "intelligence", "wisdom"]:
        ru = STAT_RU[key]
        buffed = get_buffed_stat(player, key)
        base = stats.get(key, 10)
        buff_note = f" <i>(+{buffed - base} от бафа)</i>" if buffed != base else ""
        lines.append(f"{STAT_EMOJIS.get(key, '•')} <b>{ru.capitalize()}:</b> {buffed} ({mod_str(buffed)}){buff_note}")
    if buffs:
        lines.append("")
        lines.append("<b>── Активные бафы ──</b>")
        for bname, b in buffs.items():
            sign = "+" if b["value"] >= 0 else ""
            ru_stat = STAT_RU.get(b["stat"], b["stat"])
            lines.append(f"⚡ <b>{bname}</b>: {ru_stat} {sign}{b['value']} — осталось постов: {b['duration']}")
    return "\n".join(lines)

def decrement_buffs(player, chat_id=None):
    buffs = player.get("buffs", {})
    expired = [name for name, b in buffs.items() if b["duration"] <= 1]
    for name in expired:
        del buffs[name]
        if chat_id:
            try:
                bot.send_message(chat_id, f"⏰ Бафф «{name}» закончился.")
            except Exception:
                pass
    for name in list(buffs.keys()):
        buffs[name]["duration"] -= 1
    player["buffs"] = buffs

def award_xp(data, chat_id, uid, player, amount):
    old_level = player["level"]
    player["xp"] += amount
    new_level = current_level_from_xp(player["xp"])
    player["level"] = new_level
    lvl_up_text = ""
    if new_level > old_level:
        lvl_up_text = f"\n🎉 <b>ПОВЫШЕНИЕ УРОВНЯ!</b> {old_level} → {new_level}\nБонус мастерства: +{proficiency_bonus(new_level)}"
        try:
            bot.send_message(int(uid), f"🎉 Ты повысился до уровня {new_level}! Бонус мастерства: +{proficiency_bonus(new_level)}")
        except Exception:
            pass
    set_player(data, chat_id, uid, player)
    return lvl_up_text

def item_description(item_name, item_data):
    if not item_data:
        return "Предмет"
    if item_data.get("type") == "heal":
        return f"🩹 Лечение: {item_data.get('dice', '?')}"
    elif item_data.get("type") == "buff":
        ru = STAT_RU.get(item_data.get("stat", ""), "?")
        v = item_data.get("value", 0)
        d = item_data.get("duration", 0)
        sign = "+" if v >= 0 else ""
        return f"⚡ {sign}{v} к {ru} на {d} постов"
    return "Предмет"

# ─── CREATION STATE ───────────────────────────────────────────────────────────

creation_state = {}  # uid -> state dict

STANDARD_POOL = [15, 14, 13, 12, 10]
POINT_BUY_POOL = [15, 14, 13, 12, 8]

# ─── FIGHT STATE ──────────────────────────────────────────────────────────────

active_fights = {}  # chat_id -> fight dict

# ─── MASTER GUARD ─────────────────────────────────────────────────────────────

def is_master(msg):
    return msg.from_user.id == MASTER_ID

def master_only(func):
    def wrapper(msg):
        if not is_master(msg):
            bot.send_message(msg.chat.id, "❌ Только мастер может использовать эту команду.")
            return
        func(msg)
    return wrapper

def resolve_target(data, chat_id, msg_text):
    match = re.search(r"@(\w+)", msg_text)
    if not match:
        return None, None, None, "❌ Укажи пользователя (@ник)."
    username = match.group(1)
    uid, player = find_user_by_username(data, chat_id, username)
    if not player:
        return None, None, None, f"❌ Игрок @{username} не найден в этом чате."
    return uid, username, player, None

# ─── /start ───────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["start"])
def cmd_start(msg):
    data = load_data()
    record_chat(data, msg)
    save_data(data)
    cmd_help(msg)

# ─── /help ────────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["help"])
def cmd_help(msg):
    text = (
        "🎮 <b>КОМАНДЫ ИГРОКОВ:</b>\n"
        "/create — создать персонажа\n"
        "/profile — показать профиль\n"
        "/check [стат] — бросить d20 + модификатор\n"
        "/inventory — показать инвентарь\n"
        "/use [предмет] — использовать предмет\n"
        "/buffs — показать активные баффы\n"
        "/my chars — показать всех персонажей в разных чатах\n"
        "/attack — атаковать НПС (в бою)\n"
        "/retreat — отступить (в бою)\n\n"
        "👑 <b>КОМАНДЫ МАСТЕРА (только ID 7875497705):</b>\n"
        "/set [стат] [значение] @ник — изменить характеристику\n"
        "/hp [+/-число или max] @ник — изменить HP\n"
        "/rest @ник — полное восстановление + снятие баффов\n"
        "/buff [название] [стат] [+/-число] @ник — добавить бафф\n"
        "/debuff [название] [стат] [-число] @ник — добавить дебафф\n"
        "/clear buffs @ник — снять все баффы\n"
        "/xp [+число] @ник — начислить опыт\n"
        "/item give [предмет] [количество] @ник — выдать предмет\n"
        "/item remove [предмет] [количество] @ник — забрать предмет\n"
        "/item create [название] [тип] [параметры] — создать предмет\n"
        "/npc create [имя] [hp] [сила] [ловкость] [телосложение] — создать НПС\n"
        "/npc list — список НПС\n"
        "/npc delete [имя] — удалить НПС\n"
        "/npc hp [+/-число] [имя] — изменить HP НПС\n"
        "/fight start @ник vs [нпс] — начать бой\n"
        "/fight end — завершить бой\n"
        "/profile @ник — посмотреть профиль игрока\n"
        "/save — сохранить данные\n"
        "/load — загрузить данные"
    )
    bot.send_message(msg.chat.id, text, parse_mode="HTML")

# ─── /create ──────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["create"])
def cmd_create(msg):
    data = load_data()
    record_chat(data, msg)
    save_data(data)
    uid = msg.from_user.id
    creation_state[uid] = {"step": "race", "chat_id": msg.chat.id}
    markup = types.InlineKeyboardMarkup(row_width=2)
    buttons = [types.InlineKeyboardButton(r, callback_data=f"race_{r}") for r in RACES]
    markup.add(*buttons)
    bot.send_message(msg.chat.id, "🧬 <b>Выбери расу своего персонажа:</b>", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda c: c.data.startswith("race_"))
def on_race_select(call):
    uid = call.from_user.id
    bot.answer_callback_query(call.id)
    if uid not in creation_state or creation_state[uid].get("step") != "race":
        return
    race = call.data[5:]
    creation_state[uid]["race"] = race
    creation_state[uid]["step"] = "method"
    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("🎲 Стандартный набор (15,14,13,12,10)", callback_data="method_standard"),
        types.InlineKeyboardButton("📊 Распределить очки (15,14,13,12,8)", callback_data="method_pointbuy"),
        types.InlineKeyboardButton("✏️ Вписать вручную (1–20 для каждого)", callback_data="method_manual"),
    )
    bot.send_message(call.message.chat.id, f"⚔️ Раса: <b>{race}</b>\n\nВыбери метод распределения характеристик:", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda c: c.data.startswith("method_"))
def on_method_select(call):
    uid = call.from_user.id
    bot.answer_callback_query(call.id)
    if uid not in creation_state or creation_state[uid].get("step") != "method":
        return
    method = call.data[7:]
    state = creation_state[uid]
    state["method"] = method
    if method == "standard":
        state["pool"] = list(STANDARD_POOL)
        state["assigned"] = []
        state["step"] = "name"
        bot.send_message(call.message.chat.id, "✏️ Введи имя своего персонажа:")
    elif method == "pointbuy":
        state["pool"] = list(POINT_BUY_POOL)
        state["assigned"] = []
        state["step"] = "name"
        bot.send_message(call.message.chat.id, "✏️ Введи имя своего персонажа:")
    elif method == "manual":
        state["assigned"] = []
        state["stat_idx"] = 0
        state["step"] = "name"
        bot.send_message(call.message.chat.id, "✏️ Введи имя своего персонажа:")

@bot.message_handler(func=lambda msg: msg.from_user.id in creation_state and creation_state[msg.from_user.id].get("step") == "name")
def on_create_name(msg):
    uid = msg.from_user.id
    state = creation_state[uid]
    state["name"] = msg.text.strip()
    method = state["method"]
    if method == "standard":
        state["step"] = "assign_buttons"
        state["stat_idx"] = 0
        _send_assign_buttons(msg.chat.id, uid)
    elif method == "pointbuy":
        state["step"] = "assign_buttons"
        state["stat_idx"] = 0
        _send_assign_buttons(msg.chat.id, uid)
    elif method == "manual":
        state["step"] = "manual_input"
        state["stat_idx"] = 0
        _ask_manual_stat(msg.chat.id, uid)

# ─── Assign with buttons ──────────────────────────────────────────────────────

def _send_assign_buttons(chat_id, uid):
    state = creation_state[uid]
    stat_ru = STAT_NAMES[state["stat_idx"]]
    pool = state["pool"]
    markup = types.InlineKeyboardMarkup(row_width=3)
    buttons = [types.InlineKeyboardButton(str(v), callback_data=f"assign_{v}_{i}") for i, v in enumerate(pool)]
    markup.add(*buttons)
    bot.send_message(chat_id, f"Назначь значение для <b>{stat_ru}</b>:\nОставшийся пул: {pool}", reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda c: c.data.startswith("assign_"))
def on_assign_stat(call):
    uid = call.from_user.id
    bot.answer_callback_query(call.id)
    if uid not in creation_state or creation_state[uid].get("step") != "assign_buttons":
        return
    state = creation_state[uid]
    parts = call.data.split("_")
    value = int(parts[1])
    idx_in_pool = int(parts[2])
    if idx_in_pool >= len(state["pool"]) or state["pool"][idx_in_pool] != value:
        bot.send_message(call.message.chat.id, "⚠️ Это значение уже выбрано. Выбери другое.")
        return
    state["assigned"].append(value)
    state["pool"].pop(idx_in_pool)
    state["stat_idx"] += 1
    if state["stat_idx"] >= len(STAT_NAMES):
        _finalize_character(call.message.chat.id, uid, call.from_user.username or "")
    else:
        _send_assign_buttons(call.message.chat.id, uid)

# ─── Manual stat input ────────────────────────────────────────────────────────

def _ask_manual_stat(chat_id, uid):
    state = creation_state[uid]
    stat_ru = STAT_NAMES[state["stat_idx"]]
    bot.send_message(chat_id, f"Введи значение для <b>{stat_ru}</b> (от 1 до 20):", parse_mode="HTML")

@bot.message_handler(func=lambda msg: msg.from_user.id in creation_state and creation_state[msg.from_user.id].get("step") == "manual_input")
def on_manual_stat(msg):
    uid = msg.from_user.id
    state = creation_state[uid]
    try:
        value = int(msg.text.strip())
        if not (1 <= value <= 20):
            raise ValueError
    except ValueError:
        bot.send_message(msg.chat.id, "❌ Введи число от 1 до 20.")
        return
    state["assigned"].append(value)
    state["stat_idx"] += 1
    if state["stat_idx"] >= len(STAT_NAMES):
        _finalize_character(msg.chat.id, uid, msg.from_user.username or "")
    else:
        _ask_manual_stat(msg.chat.id, uid)

# ─── Finalize ─────────────────────────────────────────────────────────────────

def _finalize_character(chat_id, uid, username):
    state = creation_state.pop(uid)
    player = make_character(state["name"], state["race"], state["assigned"])
    player["telegram_username"] = username
    data = load_data()
    set_player(data, chat_id, uid, player)
    bot.send_message(chat_id, _creation_confirm(player), parse_mode="HTML")

def _creation_confirm(player):
    stats = player["stats"]
    lines = [
        "✅ <b>Персонаж создан!</b>\n",
        f"👤 <b>Имя:</b> {player['name']}",
        f"🧬 <b>Раса:</b> {player.get('race', '—')}",
        f"⭐ Уровень: {player['level']} | ✨ Опыт: {player['xp']}",
        f"❤️ HP: {player['hp_current']}/{player['hp_max']}",
        f"🛡️ КД: {player['armor_class']} | 👁️ Пассивная внимательность: {player['passive_perception']}",
        "",
        "<b>Характеристики:</b>",
    ]
    for key in ["strength", "dexterity", "constitution", "intelligence", "wisdom"]:
        ru = STAT_RU[key]
        v = stats[key]
        lines.append(f"• {ru.capitalize()}: {v} ({mod_str(v)})")
    return "\n".join(lines)

# ─── /my chars ────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["my"])
def cmd_my(msg):
    parts = msg.text.strip().split()
    if len(parts) >= 2 and parts[1].lower() == "chars":
        _my_chars(msg)

def _my_chars(msg):
    uid = str(msg.from_user.id)
    data = load_data()
    chats_info = data.get("chats", {})
    players_data = data.get("players", {})
    found = []
    for chat_id, chat_players in players_data.items():
        if uid in chat_players:
            p = chat_players[uid]
            chat_meta = chats_info.get(chat_id, {})
            chat_title = chat_meta.get("title", f"Чат {chat_id}")
            name = p.get("name", "—")
            race = p.get("race", "—")
            level = p.get("level", 1)
            found.append(f"• <b>{chat_title}</b>: {name} ({race}, Уровень {level})")
    if not found:
        bot.send_message(msg.chat.id, "📋 У тебя пока нет персонажей ни в одном чате.")
        return
    text = "📋 <b>Твои персонажи:</b>\n" + "\n".join(found)
    bot.send_message(msg.chat.id, text, parse_mode="HTML")

# ─── /profile ─────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["profile"])
def cmd_profile(msg):
    data = load_data()
    record_chat(data, msg)
    uid = msg.from_user.id
    chat_id = msg.chat.id
    parts = msg.text.strip().split()
    if len(parts) > 1:
        if uid != MASTER_ID:
            bot.send_message(chat_id, "❌ Только мастер может смотреть профили других игроков.")
            return
        target_un = parts[1].lstrip("@")
        target_id, player = find_user_by_username(data, chat_id, target_un)
        if not player:
            bot.send_message(chat_id, f"❌ Игрок @{target_un} не найден в этом чате.")
            return
        save_data(data)
        bot.send_message(chat_id, profile_text(player, f"@{target_un}"), parse_mode="HTML")
    else:
        player = get_player(data, chat_id, uid)
        if not player:
            bot.send_message(chat_id, "❌ У тебя нет персонажа в этом чате. Используй /create")
            return
        decrement_buffs(player, chat_id=chat_id)
        set_player(data, chat_id, uid, player)
        bot.send_message(chat_id, profile_text(player), parse_mode="HTML")

# ─── /check ───────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["check"])
def cmd_check(msg):
    data = load_data()
    uid = msg.from_user.id
    chat_id = msg.chat.id
    player = get_player(data, chat_id, uid)
    if not player:
        bot.send_message(chat_id, "❌ У тебя нет персонажа в этом чате. Используй /create")
        return
    parts = msg.text.strip().split(maxsplit=1)
    if len(parts) < 2 or parts[1].lower() not in STAT_KEYS:
        bot.send_message(chat_id, f"❌ Укажи характеристику: /check [{' | '.join(STAT_NAMES)}]")
        return
    stat_ru = parts[1].lower()
    stat_key = STAT_KEYS[stat_ru]
    buffed = get_buffed_stat(player, stat_key)
    mod = modifier(buffed)
    d20 = roll(20)
    total = d20 + mod
    result = "✅ Успех!" if total >= 15 else "❌ Провал!"
    sign = f"+{mod}" if mod >= 0 else str(mod)
    text = (
        f"🎲 <b>Проверка {stat_ru}</b>\n"
        f"Бросок: {d20} {sign} = <b>{total}</b>\n"
        f"Сложность: 15 — {result}"
    )
    decrement_buffs(player, chat_id=chat_id)
    set_player(data, chat_id, uid, player)
    bot.send_message(chat_id, text, parse_mode="HTML")

# ─── /inventory ───────────────────────────────────────────────────────────────

@bot.message_handler(commands=["inventory"])
def cmd_inventory(msg):
    data = load_data()
    uid = msg.from_user.id
    chat_id = msg.chat.id
    player = get_player(data, chat_id, uid)
    if not player:
        bot.send_message(chat_id, "❌ У тебя нет персонажа в этом чате. Используй /create")
        return
    inv = player.get("inventory", {})
    if not inv:
        bot.send_message(chat_id, "🎒 Инвентарь пуст.")
        return
    items_db = data.get("items", {})
    lines = ["🎒 <b>Инвентарь:</b>"]
    for iname, qty in inv.items():
        desc = item_description(iname, items_db.get(iname, {}))
        lines.append(f"• <b>{iname.capitalize()}</b> x{qty} — {desc}")
    bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML")

# ─── /use ─────────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["use"])
def cmd_use(msg):
    data = load_data()
    uid = msg.from_user.id
    chat_id = msg.chat.id
    player = get_player(data, chat_id, uid)
    if not player:
        bot.send_message(chat_id, "❌ У тебя нет персонажа в этом чате. Используй /create")
        return
    parts = msg.text.strip().split(maxsplit=1)
    if len(parts) < 2:
        bot.send_message(chat_id, "❌ Укажи предмет: /use [предмет]")
        return
    item_name = parts[1].lower().strip()
    inv = player.get("inventory", {})
    if item_name not in inv or inv[item_name] <= 0:
        bot.send_message(chat_id, f"❌ У тебя нет предмета «{item_name}».")
        return
    item_data = data.get("items", {}).get(item_name)
    if not item_data:
        bot.send_message(chat_id, f"❌ Данные о предмете «{item_name}» не найдены.")
        return
    inv[item_name] -= 1
    if inv[item_name] == 0:
        del inv[item_name]
    player["inventory"] = inv
    itype = item_data.get("type")
    if itype == "heal":
        parsed = parse_dice(item_data.get("dice", "1d4"))
        if not parsed:
            bot.send_message(chat_id, "❌ Ошибка формулы предмета.")
            return
        count, sides, bonus = parsed
        healed, roll_str = roll_dice(count, sides, bonus)
        old_hp = player["hp_current"]
        player["hp_current"] = min(player["hp_max"], old_hp + healed)
        actual = player["hp_current"] - old_hp
        text = (
            f"💊 Используешь <b>{item_name}</b>!\n"
            f"Бросок: {roll_str} = {healed}\n"
            f"Восстановлено HP: +{actual}\n"
            f"❤️ HP: {player['hp_current']}/{player['hp_max']}"
        )
    elif itype == "buff":
        stat_key = item_data.get("stat", "strength")
        value = item_data.get("value", 0)
        duration = item_data.get("duration", 2)
        buffs = player.get("buffs", {})
        buffs[item_name] = {"stat": stat_key, "value": value, "duration": duration}
        player["buffs"] = buffs
        ru_stat = STAT_RU.get(stat_key, stat_key)
        sign = "+" if value >= 0 else ""
        text = (
            f"⚡ Используешь <b>{item_name}</b>!\n"
            f"{sign}{value} к {ru_stat} на {duration} поста(-ов)."
        )
    else:
        bot.send_message(chat_id, "❌ Неизвестный тип предмета.")
        return
    set_player(data, chat_id, uid, player)
    bot.send_message(chat_id, text, parse_mode="HTML")

# ─── /buffs ───────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["buffs"])
def cmd_buffs(msg):
    data = load_data()
    uid = msg.from_user.id
    chat_id = msg.chat.id
    player = get_player(data, chat_id, uid)
    if not player:
        bot.send_message(chat_id, "❌ У тебя нет персонажа в этом чате. Используй /create")
        return
    buffs = player.get("buffs", {})
    if not buffs:
        bot.send_message(chat_id, "✨ Нет активных бафов.")
        return
    lines = ["⚡ <b>Активные бафы:</b>"]
    for name, b in buffs.items():
        sign = "+" if b["value"] >= 0 else ""
        ru_stat = STAT_RU.get(b["stat"], b["stat"])
        lines.append(f"• <b>{name}</b>: {ru_stat} {sign}{b['value']}, осталось постов: {b['duration']}")
    bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML")

# ─── /set ─────────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["set"])
@master_only
def cmd_set(msg):
    data = load_data()
    chat_id = msg.chat.id
    parts = msg.text.strip().split()
    if len(parts) < 4:
        bot.send_message(chat_id, "❌ Формат: /set [стат] [значение] @ник")
        return
    stat_ru = parts[1].lower()
    if stat_ru not in STAT_KEYS:
        bot.send_message(chat_id, f"❌ Неизвестная характеристика. Доступные: {', '.join(STAT_NAMES)}")
        return
    try:
        value = int(parts[2])
    except ValueError:
        bot.send_message(chat_id, "❌ Значение должно быть числом.")
        return
    uid, username, player, err = resolve_target(data, chat_id, msg.text)
    if err:
        bot.send_message(chat_id, err)
        return
    stat_key = STAT_KEYS[stat_ru]
    player["stats"][stat_key] = value
    if stat_key == "constitution":
        player["hp_max"] = 10 + modifier(value) + (player["level"] - 1) * 2
        player["hp_current"] = min(player["hp_current"], player["hp_max"])
    if stat_key == "wisdom":
        player["passive_perception"] = 10 + modifier(value)
    set_player(data, chat_id, uid, player)
    bot.send_message(chat_id, f"✅ <b>{stat_ru.capitalize()}</b> @{username} изменена на {value} ({mod_str(value)}).", parse_mode="HTML")
    try:
        bot.send_message(int(uid), f"⚙️ Мастер изменил твою характеристику <b>{stat_ru}</b> на {value} ({mod_str(value)}).", parse_mode="HTML")
    except Exception:
        pass

# ─── /hp ──────────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["hp"])
@master_only
def cmd_hp(msg):
    data = load_data()
    chat_id = msg.chat.id
    parts = msg.text.strip().split()
    if len(parts) < 3:
        bot.send_message(chat_id, "❌ Формат: /hp [+/-число или max] @ник")
        return
    uid, username, player, err = resolve_target(data, chat_id, msg.text)
    if err:
        bot.send_message(chat_id, err)
        return
    change_str = parts[1]
    if change_str.lower() == "max":
        player["hp_current"] = player["hp_max"]
        msg_text = f"❤️ HP @{username} восстановлен до максимума ({player['hp_max']})."
    else:
        try:
            change = int(change_str)
        except ValueError:
            bot.send_message(chat_id, "❌ Укажи +/- число или max.")
            return
        player["hp_current"] = max(0, min(player["hp_max"], player["hp_current"] + change))
        sign = "+" if change >= 0 else ""
        msg_text = f"❤️ HP @{username}: {sign}{change} → {player['hp_current']}/{player['hp_max']}"
    set_player(data, chat_id, uid, player)
    bot.send_message(chat_id, msg_text)
    try:
        bot.send_message(int(uid), f"❤️ Мастер изменил твои HP: {player['hp_current']}/{player['hp_max']}")
    except Exception:
        pass

# ─── /rest ────────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["rest"])
@master_only
def cmd_rest(msg):
    data = load_data()
    chat_id = msg.chat.id
    uid, username, player, err = resolve_target(data, chat_id, msg.text)
    if err:
        bot.send_message(chat_id, err)
        return
    player["hp_current"] = player["hp_max"]
    player["buffs"] = {}
    set_player(data, chat_id, uid, player)
    bot.send_message(chat_id, f"😴 @{username} отдохнул: HP восстановлен, все бафы сняты.")
    try:
        bot.send_message(int(uid), "😴 Мастер дал тебе отдых: HP восстановлен, бафы сняты.")
    except Exception:
        pass

# ─── /buff ────────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["buff"])
@master_only
def cmd_buff(msg):
    data = load_data()
    chat_id = msg.chat.id
    parts = msg.text.strip().split()
    if len(parts) < 5:
        bot.send_message(chat_id, "❌ Формат: /buff [название] [стат] [+/-значение] @ник")
        return
    buff_name = parts[1]
    stat_ru = parts[2].lower()
    if stat_ru not in STAT_KEYS:
        bot.send_message(chat_id, "❌ Неизвестная характеристика.")
        return
    try:
        value = int(parts[3])
    except ValueError:
        bot.send_message(chat_id, "❌ Значение должно быть числом.")
        return
    uid, username, player, err = resolve_target(data, chat_id, msg.text)
    if err:
        bot.send_message(chat_id, err)
        return
    stat_key = STAT_KEYS[stat_ru]
    player.setdefault("buffs", {})[buff_name] = {"stat": stat_key, "value": value, "duration": 10}
    set_player(data, chat_id, uid, player)
    sign = "+" if value >= 0 else ""
    bot.send_message(chat_id, f"⚡ Баф <b>{buff_name}</b> добавлен @{username}: {stat_ru} {sign}{value} на 10 постов.", parse_mode="HTML")
    try:
        bot.send_message(int(uid), f"⚡ Мастер добавил баф <b>{buff_name}</b>: {stat_ru} {sign}{value} на 10 постов.", parse_mode="HTML")
    except Exception:
        pass

# ─── /debuff ──────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["debuff"])
@master_only
def cmd_debuff(msg):
    data = load_data()
    chat_id = msg.chat.id
    parts = msg.text.strip().split()
    if len(parts) < 5:
        bot.send_message(chat_id, "❌ Формат: /debuff [название] [стат] [-значение] @ник")
        return
    debuff_name = parts[1]
    stat_ru = parts[2].lower()
    if stat_ru not in STAT_KEYS:
        bot.send_message(chat_id, "❌ Неизвестная характеристика.")
        return
    try:
        value = int(parts[3])
    except ValueError:
        bot.send_message(chat_id, "❌ Значение должно быть числом.")
        return
    uid, username, player, err = resolve_target(data, chat_id, msg.text)
    if err:
        bot.send_message(chat_id, err)
        return
    stat_key = STAT_KEYS[stat_ru]
    player.setdefault("buffs", {})[debuff_name] = {"stat": stat_key, "value": value, "duration": 10}
    set_player(data, chat_id, uid, player)
    bot.send_message(chat_id, f"🔻 Дебаф <b>{debuff_name}</b> добавлен @{username}: {stat_ru} {value} на 10 постов.", parse_mode="HTML")
    try:
        bot.send_message(int(uid), f"🔻 Мастер наложил дебаф <b>{debuff_name}</b>: {stat_ru} {value} на 10 постов.", parse_mode="HTML")
    except Exception:
        pass

# ─── /clear ───────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["clear"])
@master_only
def cmd_clear(msg):
    data = load_data()
    chat_id = msg.chat.id
    parts = msg.text.strip().split()
    if len(parts) < 3 or parts[1].lower() != "buffs":
        bot.send_message(chat_id, "❌ Формат: /clear buffs @ник")
        return
    uid, username, player, err = resolve_target(data, chat_id, msg.text)
    if err:
        bot.send_message(chat_id, err)
        return
    player["buffs"] = {}
    set_player(data, chat_id, uid, player)
    bot.send_message(chat_id, f"🧹 Все бафы @{username} удалены.")
    try:
        bot.send_message(int(uid), "🧹 Мастер снял все твои бафы.")
    except Exception:
        pass

# ─── /xp ──────────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["xp"])
@master_only
def cmd_xp(msg):
    data = load_data()
    chat_id = msg.chat.id
    parts = msg.text.strip().split()
    if len(parts) < 3:
        bot.send_message(chat_id, "❌ Формат: /xp [+число] @ник")
        return
    try:
        amount = int(parts[1].lstrip("+"))
    except ValueError:
        bot.send_message(chat_id, "❌ Укажи количество опыта числом.")
        return
    uid, username, player, err = resolve_target(data, chat_id, msg.text)
    if err:
        bot.send_message(chat_id, err)
        return
    lvl_up_text = award_xp(data, chat_id, uid, player, amount)
    bot.send_message(chat_id, f"✨ @{username} получил +{amount} XP (всего: {player['xp']}){lvl_up_text}", parse_mode="HTML")
    try:
        bot.send_message(int(uid), f"✨ Ты получил +{amount} XP (всего: {player['xp']}){lvl_up_text}", parse_mode="HTML")
    except Exception:
        pass

# ─── /item ────────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["item"])
@master_only
def cmd_item(msg):
    parts = msg.text.strip().split()
    if len(parts) < 2:
        bot.send_message(msg.chat.id, "❌ Укажи действие: create / give / remove")
        return
    action = parts[1].lower()
    if action == "create":
        _item_create(msg)
    elif action in ("give", "remove"):
        _item_give_remove(msg, action)
    else:
        bot.send_message(msg.chat.id, "❌ Неизвестное действие. Используй: create / give / remove")

def _item_create(msg):
    text = msg.text.strip()
    quoted = re.match(r'/item\s+create\s+"([^"]+)"\s+(.*)', text, re.IGNORECASE)
    if quoted:
        item_name = quoted.group(1).lower()
        rest = quoted.group(2).strip().split()
    else:
        parts = text.split()
        if len(parts) < 4:
            bot.send_message(msg.chat.id,
                '❌ Формат:\n'
                '/item create [название] heal [XdY+Z]\n'
                '/item create [название] buff [стат] [значение] [длительность]')
            return
        item_name = parts[2].lower()
        rest = parts[3:]
    if not rest:
        bot.send_message(msg.chat.id, "❌ Укажи тип предмета: heal или buff")
        return
    itype = rest[0].lower()
    data = load_data()
    items_db = data.setdefault("items", {})
    if itype == "heal":
        if len(rest) < 2:
            bot.send_message(msg.chat.id, "❌ Формат: /item create [название] heal [XdY+Z]")
            return
        dice_formula = rest[1]
        parsed = parse_dice(dice_formula)
        if not parsed:
            bot.send_message(msg.chat.id, f"❌ Неверная формула: {dice_formula}. Пример: 2d4+2")
            return
        items_db[item_name] = {"type": "heal", "dice": dice_formula}
        save_data(data)
        bot.send_message(msg.chat.id, f"✅ Предмет <b>{item_name}</b> создан: лечение {dice_formula}.", parse_mode="HTML")
    elif itype == "buff":
        if len(rest) < 4:
            bot.send_message(msg.chat.id, "❌ Формат: /item create [название] buff [стат] [значение] [длительность]")
            return
        stat_ru = rest[1].lower()
        if stat_ru not in STAT_KEYS:
            bot.send_message(msg.chat.id, f"❌ Неизвестная характеристика: {stat_ru}")
            return
        try:
            value = int(rest[2])
            duration = int(rest[3])
        except ValueError:
            bot.send_message(msg.chat.id, "❌ Значение и длительность должны быть числами.")
            return
        stat_key = STAT_KEYS[stat_ru]
        sign = "+" if value >= 0 else ""
        items_db[item_name] = {"type": "buff", "stat": stat_key, "value": value, "duration": duration}
        save_data(data)
        bot.send_message(msg.chat.id, f"✅ Предмет <b>{item_name}</b> создан: {sign}{value} к {stat_ru} на {duration} постов.", parse_mode="HTML")
    else:
        bot.send_message(msg.chat.id, "❌ Тип предмета должен быть heal или buff.")

def _item_give_remove(msg, action):
    data = load_data()
    chat_id = msg.chat.id
    text = msg.text.strip()
    parts = text.split()
    at_idx = next((i for i, p in enumerate(parts) if p.startswith("@")), -1)
    if at_idx < 0 or at_idx < 4:
        bot.send_message(chat_id, f"❌ Формат: /item {action} [предмет] [кол-во] @ник")
        return
    try:
        qty = int(parts[at_idx - 1])
    except (ValueError, IndexError):
        bot.send_message(chat_id, "❌ Укажи количество числом.")
        return
    item_name = " ".join(parts[2:at_idx - 1]).lower().strip()
    if not item_name:
        bot.send_message(chat_id, "❌ Укажи название предмета.")
        return
    uid, username, player, err = resolve_target(data, chat_id, text)
    if err:
        bot.send_message(chat_id, err)
        return
    inv = player.setdefault("inventory", {})
    if action == "give":
        if item_name not in data.get("items", {}):
            bot.send_message(chat_id, f"⚠️ Предмет «{item_name}» не найден в базе. Сначала создай через /item create.")
            return
        inv[item_name] = inv.get(item_name, 0) + qty
        set_player(data, chat_id, uid, player)
        bot.send_message(chat_id, f"🎒 @{username} получил {qty}x <b>{item_name}</b>.", parse_mode="HTML")
        try:
            bot.send_message(int(uid), f"🎒 Мастер выдал тебе {qty}x <b>{item_name}</b>.", parse_mode="HTML")
        except Exception:
            pass
    else:
        current = inv.get(item_name, 0)
        if current < qty:
            bot.send_message(chat_id, f"❌ У @{username} только {current}x {item_name}.")
            return
        inv[item_name] = current - qty
        if inv[item_name] == 0:
            del inv[item_name]
        set_player(data, chat_id, uid, player)
        bot.send_message(chat_id, f"🗑️ У @{username} забрано {qty}x <b>{item_name}</b>.", parse_mode="HTML")
        try:
            bot.send_message(int(uid), f"🗑️ Мастер забрал у тебя {qty}x <b>{item_name}</b>.", parse_mode="HTML")
        except Exception:
            pass

# ─── NPC COMMANDS ─────────────────────────────────────────────────────────────

@bot.message_handler(commands=["npc"])
@master_only
def cmd_npc(msg):
    parts = msg.text.strip().split()
    if len(parts) < 2:
        bot.send_message(msg.chat.id, "❌ Укажи действие: create / list / delete / hp")
        return
    action = parts[1].lower()
    if action == "create":
        _npc_create(msg, parts)
    elif action == "list":
        _npc_list(msg)
    elif action == "delete":
        _npc_delete(msg, parts)
    elif action == "hp":
        _npc_hp(msg, parts)
    else:
        bot.send_message(msg.chat.id, "❌ Действия: create / list / delete / hp")

def _npc_create(msg, parts):
    if len(parts) < 7:
        bot.send_message(msg.chat.id, "❌ Формат: /npc create [имя] [hp] [сила] [ловкость] [телосложение]")
        return
    name = parts[2]
    try:
        hp = int(parts[3])
        strength = int(parts[4])
        dexterity = int(parts[5])
        constitution = int(parts[6])
    except ValueError:
        bot.send_message(msg.chat.id, "❌ HP и характеристики должны быть числами.")
        return
    data = load_data()
    data.setdefault("npcs", {})[name] = {
        "hp_max": hp, "hp_current": hp,
        "strength": strength, "dexterity": dexterity, "constitution": constitution,
    }
    save_data(data)
    bot.send_message(msg.chat.id,
        f"👹 НПС <b>{name}</b> создан!\nHP: {hp} | Сила: {strength} | Ловкость: {dexterity} | Телосложение: {constitution}",
        parse_mode="HTML")

def _npc_list(msg):
    data = load_data()
    npcs = data.get("npcs", {})
    if not npcs:
        bot.send_message(msg.chat.id, "📋 Нет созданных НПС.")
        return
    lines = ["👹 <b>Список НПС:</b>"]
    for name, npc in npcs.items():
        lines.append(f"• <b>{name}</b> — HP: {npc['hp_current']}/{npc['hp_max']} | Сила: {npc['strength']} | Ловкость: {npc['dexterity']}")
    bot.send_message(msg.chat.id, "\n".join(lines), parse_mode="HTML")

def _npc_delete(msg, parts):
    if len(parts) < 3:
        bot.send_message(msg.chat.id, "❌ Формат: /npc delete [имя]")
        return
    name = parts[2]
    data = load_data()
    npcs = data.get("npcs", {})
    if name not in npcs:
        bot.send_message(msg.chat.id, f"❌ НПС «{name}» не найден.")
        return
    del npcs[name]
    save_data(data)
    bot.send_message(msg.chat.id, f"🗑️ НПС <b>{name}</b> удалён.", parse_mode="HTML")

def _npc_hp(msg, parts):
    if len(parts) < 4:
        bot.send_message(msg.chat.id, "❌ Формат: /npc hp [+/-число] [имя]")
        return
    try:
        change = int(parts[2])
    except ValueError:
        bot.send_message(msg.chat.id, "❌ Укажи число (например +5 или -3).")
        return
    name = " ".join(parts[3:])
    data = load_data()
    npcs = data.get("npcs", {})
    if name not in npcs:
        bot.send_message(msg.chat.id, f"❌ НПС «{name}» не найден.")
        return
    npc = npcs[name]
    npc["hp_current"] = max(0, min(npc["hp_max"], npc["hp_current"] + change))
    for fight in active_fights.values():
        if fight["npc_name"] == name:
            fight["npc_data"]["hp_current"] = npc["hp_current"]
    save_data(data)
    sign = "+" if change >= 0 else ""
    bot.send_message(msg.chat.id, f"❤️ HP НПС <b>{name}</b>: {sign}{change} → {npc['hp_current']}/{npc['hp_max']}", parse_mode="HTML")

# ─── FIGHT COMMANDS ───────────────────────────────────────────────────────────

@bot.message_handler(commands=["fight"])
@master_only
def cmd_fight(msg):
    parts = msg.text.strip().split()
    if len(parts) < 2:
        bot.send_message(msg.chat.id, "❌ Укажи: start / end")
        return
    action = parts[1].lower()
    if action == "start":
        _fight_start(msg)
    elif action == "end":
        _fight_end(msg)
    else:
        bot.send_message(msg.chat.id, "❌ Используй: /fight start @ник vs [НПС] или /fight end")

def _fight_start(msg):
    text = msg.text.strip()
    chat_id = msg.chat.id
    m = re.search(r"@(\w+)\s+vs\s+(.+)", text, re.IGNORECASE)
    if not m:
        bot.send_message(chat_id, "❌ Формат: /fight start @ник vs [имя_нпс]")
        return
    player_username = m.group(1)
    npc_name = m.group(2).strip()
    data = load_data()
    uid, player = find_user_by_username(data, chat_id, player_username)
    if not player:
        bot.send_message(chat_id, f"❌ Игрок @{player_username} не найден в этом чате.")
        return
    npcs = data.get("npcs", {})
    if npc_name not in npcs:
        bot.send_message(chat_id, f"❌ НПС «{npc_name}» не найден. Создай через /npc create.")
        return
    npc_data = dict(npcs[npc_name])
    active_fights[chat_id] = {
        "player_id": uid,
        "player_username": player_username,
        "npc_name": npc_name,
        "npc_data": npc_data,
    }
    bot.send_message(chat_id,
        f"⚔️ <b>БОЙ: @{player_username} vs {npc_name}!</b>\n"
        f"❤️ {npc_name} HP: {npc_data['hp_current']}/{npc_data['hp_max']}\n"
        f"@{player_username} атакует первым!\n\n"
        f"Используй /attack для атаки или /retreat для отступления.",
        parse_mode="HTML")

def _fight_end(msg):
    chat_id = msg.chat.id
    if chat_id not in active_fights:
        bot.send_message(chat_id, "❌ В этом чате нет активного боя.")
        return
    fight = active_fights.pop(chat_id)
    bot.send_message(chat_id, f"🏳️ Бой с <b>{fight['npc_name']}</b> завершён мастером.", parse_mode="HTML")

# ─── /attack ──────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["attack"])
def cmd_attack(msg):
    chat_id = msg.chat.id
    uid = str(msg.from_user.id)
    if chat_id not in active_fights:
        bot.send_message(chat_id, "❌ Нет активного боя. Мастер должен начать через /fight start.")
        return
    fight = active_fights[chat_id]
    if fight["player_id"] != uid:
        bot.send_message(chat_id, "❌ Сейчас не твой бой.")
        return
    data = load_data()
    player = get_player(data, chat_id, uid)
    if not player:
        bot.send_message(chat_id, "❌ У тебя нет персонажа.")
        return
    npc = fight["npc_data"]
    npc_name = fight["npc_name"]
    p_username = fight["player_username"]

    p_str = get_buffed_stat(player, "strength")
    p_str_mod = modifier(p_str)
    attack_roll = roll(20) + p_str_mod
    npc_dex = npc["dexterity"]
    sign = f"+{p_str_mod}" if p_str_mod >= 0 else str(p_str_mod)
    lines = [f"⚔️ <b>@{p_username} атакует {npc_name}!</b>",
             f"Бросок атаки: к20 {sign} = {attack_roll} vs Ловкость {npc_name}: {npc_dex}"]

    if attack_roll > npc_dex:
        dmg, roll_str = roll_dice(1, 6, p_str_mod)
        dmg = max(1, dmg)
        npc["hp_current"] = max(0, npc["hp_current"] - dmg)
        lines.append(f"✅ Попадание! Урон: {roll_str} = {dmg}")
        lines.append(f"❤️ {npc_name} HP: {npc['hp_current']}/{npc['hp_max']}")
        data_npcs = data.get("npcs", {})
        if npc_name in data_npcs:
            data_npcs[npc_name]["hp_current"] = npc["hp_current"]
            save_data(data)
    else:
        lines.append(f"❌ Промах! {npc_name} уклонился.")

    if npc["hp_current"] <= 0:
        lines.append(f"\n🏆 <b>Победа! {npc_name} повержен!</b>")
        lvl_up_text = award_xp(data, chat_id, uid, player, 50)
        lines.append(f"✨ @{p_username} получает 50 XP!{lvl_up_text}")
        bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML")
        active_fights.pop(chat_id, None)
        return

    npc_str_mod = modifier(npc["strength"])
    p_dex = get_buffed_stat(player, "dexterity")
    counter_roll = roll(20) + npc_str_mod
    npc_sign = f"+{npc_str_mod}" if npc_str_mod >= 0 else str(npc_str_mod)
    lines.append(f"\n🗡️ <b>{npc_name} контратакует!</b>")
    lines.append(f"Бросок атаки: к20 {npc_sign} = {counter_roll} vs Ловкость игрока: {p_dex}")

    if counter_roll > p_dex:
        npc_dmg, npc_roll_str = roll_dice(1, 4, npc_str_mod)
        npc_dmg = max(1, npc_dmg)
        player["hp_current"] = max(0, player["hp_current"] - npc_dmg)
        lines.append(f"💥 Попадание! Урон: {npc_roll_str} = {npc_dmg}")
        lines.append(f"❤️ @{p_username} HP: {player['hp_current']}/{player['hp_max']}")
    else:
        lines.append(f"✅ @{p_username} уклонился!")

    decrement_buffs(player, chat_id=chat_id)
    set_player(data, chat_id, uid, player)

    if player["hp_current"] <= 0:
        lines.append(f"\n💀 <b>@{p_username} пал в бою... Поражение.</b>")
        bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML")
        active_fights.pop(chat_id, None)
        return

    bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML")

# ─── /retreat ─────────────────────────────────────────────────────────────────

@bot.message_handler(commands=["retreat"])
def cmd_retreat(msg):
    chat_id = msg.chat.id
    uid = str(msg.from_user.id)
    if chat_id not in active_fights:
        bot.send_message(chat_id, "❌ Нет активного боя.")
        return
    fight = active_fights[chat_id]
    if fight["player_id"] != uid:
        bot.send_message(chat_id, "❌ Сейчас не твой бой.")
        return
    data = load_data()
    player = get_player(data, chat_id, uid)
    npc = fight["npc_data"]
    npc_name = fight["npc_name"]
    p_username = fight["player_username"]

    p_dex = get_buffed_stat(player, "dexterity")
    p_dex_mod = modifier(p_dex)
    retreat_roll = roll(20) + p_dex_mod
    npc_dex = npc["dexterity"]
    sign = f"+{p_dex_mod}" if p_dex_mod >= 0 else str(p_dex_mod)
    lines = [f"🏃 <b>@{p_username} пытается отступить!</b>",
             f"Бросок ловкости: к20 {sign} = {retreat_roll} vs Ловкость {npc_name}: {npc_dex}"]

    if retreat_roll > npc_dex:
        lines.append("✅ Удалось сбежать!")
        decrement_buffs(player, chat_id=chat_id)
        set_player(data, chat_id, uid, player)
        bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML")
        active_fights.pop(chat_id, None)
    else:
        lines.append(f"❌ Не удалось! {npc_name} преграждает путь.")
        npc_str_mod = modifier(npc["strength"])
        npc_dmg, npc_roll_str = roll_dice(1, 4, npc_str_mod)
        npc_dmg = max(1, npc_dmg)
        player["hp_current"] = max(0, player["hp_current"] - npc_dmg)
        lines.append(f"💥 {npc_name} наносит удар: {npc_roll_str} = {npc_dmg} урона")
        lines.append(f"❤️ @{p_username} HP: {player['hp_current']}/{player['hp_max']}")
        decrement_buffs(player, chat_id=chat_id)
        set_player(data, chat_id, uid, player)
        if player["hp_current"] <= 0:
            lines.append(f"\n💀 <b>@{p_username} пал в бою... Поражение.</b>")
            bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML")
            active_fights.pop(chat_id, None)
            return
        bot.send_message(chat_id, "\n".join(lines), parse_mode="HTML")

# ─── /save & /load ────────────────────────────────────────────────────────────

@bot.message_handler(commands=["save"])
@master_only
def cmd_save(msg):
    data = load_data()
    save_data(data)
    bot.send_message(msg.chat.id, "💾 Данные сохранены.")

@bot.message_handler(commands=["load"])
@master_only
def cmd_load(msg):
    data = load_data()
    total_players = sum(len(v) for v in data["players"].values())
    bot.send_message(msg.chat.id,
        f"📂 Данные загружены.\n"
        f"Игроков: {total_players} | Предметов: {len(data.get('items', {}))} | НПС: {len(data.get('npcs', {}))}")

# ─── MAIN ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("Bot started")
    bot.infinity_polling()
