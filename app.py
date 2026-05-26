import json
import re
import logging
import os
import threading
import webbrowser
import sqlite3
from datetime import date

import requests
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

# Secret key for session signing — override with env var in production
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key")

# Simple JSON-backed user store for demo purposes
USERS_FILE = os.path.join(os.path.dirname(__file__), "users.json")
DB_FILE = os.path.join(os.path.dirname(__file__), "app.db")


def db_connect():
    conn = sqlite3.connect(DB_FILE, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db_connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                email TEXT PRIMARY KEY,
                password TEXT,
                profile TEXT,
                dashboard TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                entry_type TEXT NOT NULL,
                entry_date TEXT NOT NULL,
                value REAL,
                details TEXT,
                UNIQUE(email, entry_type, entry_date)
            )
            """
        )
        cur.execute('CREATE INDEX IF NOT EXISTS idx_entries_email_type_date ON entries(email, entry_type, entry_date)')
        conn.commit()
    finally:
        conn.close()

    # If legacy users.json exists and DB is empty, migrate
    try:
        if os.path.exists(USERS_FILE):
            conn = db_connect()
            cur = conn.cursor()
            cur.execute('SELECT COUNT(1) as c FROM users')
            row = cur.fetchone()
            if row and row['c'] == 0:
                with open(USERS_FILE, 'r', encoding='utf-8') as f:
                    users = json.load(f)
                for email, u in (users.items() if isinstance(users, dict) else []):
                    pw = u.get('password')
                    profile = json.dumps(u.get('profile', {}))
                    dashboard_json = u.get('dashboard', {}) or {}
                    try:
                        conn.execute('INSERT OR REPLACE INTO users(email,password,profile,dashboard) VALUES (?,?,?,?)', (email, pw, profile, json.dumps(dashboard_json)))
                        migrate_dashboard_data_to_entries(email, dashboard_json, conn)
                    except Exception:
                        logging.exception('Failed to migrate user %s', email)
                conn.commit()
            conn.close()
    except Exception:
        logging.exception('Migration from users.json failed')

    # Migrate any existing dashboard JSON stored in the users table into entries, if there are no entries yet.
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute('SELECT COUNT(1) as c FROM entries')
        row = cur.fetchone()
        if row and row['c'] == 0:
            cur.execute('SELECT email,dashboard FROM users WHERE dashboard IS NOT NULL AND dashboard != ""')
            for user_row in cur.fetchall():
                try:
                    dashboard_json = json.loads(user_row['dashboard'] or '{}')
                    migrate_dashboard_data_to_entries(user_row['email'], dashboard_json, conn)
                except Exception:
                    logging.exception('Failed to migrate dashboard field for %s', user_row['email'])
            conn.commit()
        conn.close()
    except Exception:
        logging.exception('Legacy DB dashboard migration failed')


def migrate_dashboard_data_to_entries(email: str, dashboard: dict, conn=None):
    should_close = False
    if conn is None:
        conn = db_connect()
        should_close = True
    try:
        cur = conn.cursor()
        if isinstance(dashboard, dict):
            if isinstance(dashboard.get('weight_history'), list):
                for item in dashboard['weight_history']:
                    entry_date = item.get('date') or item.get('day') or str(date.today())
                    value = item.get('weight') or item.get('value')
                    if value is not None:
                        cur.execute('INSERT OR IGNORE INTO entries(email,entry_type,entry_date,value) VALUES (?,?,?,?)', (email, 'weight', entry_date, float(value)))
            if isinstance(dashboard.get('sleep_history'), list):
                for item in dashboard['sleep_history']:
                    entry_date = item.get('date') or str(date.today())
                    value = item.get('hours') or item.get('value')
                    if value is not None:
                        cur.execute('INSERT OR IGNORE INTO entries(email,entry_type,entry_date,value) VALUES (?,?,?,?)', (email, 'sleep', entry_date, float(value)))
            if isinstance(dashboard.get('water_history'), list):
                for item in dashboard['water_history']:
                    entry_date = item.get('date') or str(date.today())
                    value = item.get('liters') or item.get('value')
                    if value is not None:
                        cur.execute('INSERT OR IGNORE INTO entries(email,entry_type,entry_date,value) VALUES (?,?,?,?)', (email, 'water', entry_date, float(value)))
            if isinstance(dashboard.get('calories_history'), list):
                for item in dashboard['calories_history']:
                    entry_date = item.get('date') or str(date.today())
                    value = item.get('kcal') or item.get('value')
                    if value is not None:
                        cur.execute('INSERT OR IGNORE INTO entries(email,entry_type,entry_date,value) VALUES (?,?,?,?)', (email, 'calories', entry_date, float(value)))
            water_today = dashboard.get('water', {}).get('today')
            if water_today is not None:
                today = str(date.today())
                cur.execute('INSERT OR IGNORE INTO entries(email,entry_type,entry_date,value) VALUES (?,?,?,?)', (email, 'water', today, float(water_today)))
            sleep_last = dashboard.get('sleep', {}).get('last_night')
            if sleep_last is not None:
                today = str(date.today())
                cur.execute('INSERT OR IGNORE INTO entries(email,entry_type,entry_date,value) VALUES (?,?,?,?)', (email, 'sleep', today, float(sleep_last)))
            calories_today = dashboard.get('calories', {}).get('today')
            if calories_today is not None:
                today = str(date.today())
                cur.execute('INSERT OR IGNORE INTO entries(email,entry_type,entry_date,value) VALUES (?,?,?,?)', (email, 'calories', today, float(calories_today)))
    finally:
        if should_close:
            conn.commit()
            conn.close()


init_db()


def db_get_user(email: str):
    email = (email or '').strip().lower()
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute('SELECT email,password,profile,dashboard FROM users WHERE email = ?', (email,))
        row = cur.fetchone()
        conn.close()
        if not row:
            return None
        return {
            'email': row['email'],
            'password': row['password'],
            'profile': json.loads(row['profile']) if row['profile'] else {},
            'dashboard': json.loads(row['dashboard']) if row['dashboard'] else {}
        }
    except Exception:
        logging.exception('db_get_user failed')
        return None


def db_upsert_user(email: str, password: str = None, profile: dict = None, dashboard: dict = None):
    email = (email or '').strip().lower()
    try:
        conn = db_connect()
        cur = conn.cursor()
        existing = db_get_user(email)
        pw = existing.get('password') if existing else None
        prof = existing.get('profile') if existing else {}
        dash = existing.get('dashboard') if existing else {}
        if password is not None:
            pw = password
        if profile is not None:
            prof = profile
        if dashboard is not None:
            dash = dashboard
        cur.execute('INSERT OR REPLACE INTO users(email,password,profile,dashboard) VALUES (?,?,?,?)', (email, pw, json.dumps(prof), json.dumps(dash)))
        conn.commit()
        conn.close()
        return True
    except Exception:
        logging.exception('db_upsert_user failed')
        return False


def upsert_entry(email: str, entry_type: str, entry_date: str, value: float, details: str = None):
    email = (email or '').strip().lower()
    try:
        conn = db_connect()
        cur = conn.cursor()
        cur.execute(
            'INSERT OR REPLACE INTO entries(email,entry_type,entry_date,value,details) VALUES (?,?,?,?,?)',
            (email, entry_type, entry_date, value, details)
        )
        conn.commit()
        conn.close()
        return True
    except Exception:
        logging.exception('upsert_entry failed')
        return False


def get_user_entries(email: str, entry_type: str = None):
    email = (email or '').strip().lower()
    try:
        conn = db_connect()
        cur = conn.cursor()
        if entry_type:
            cur.execute('SELECT entry_type,entry_date,value,details FROM entries WHERE email = ? AND entry_type = ? ORDER BY entry_date ASC', (email, entry_type))
        else:
            cur.execute('SELECT entry_type,entry_date,value,details FROM entries WHERE email = ? ORDER BY entry_date ASC', (email,))
        rows = cur.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    except Exception:
        logging.exception('get_user_entries failed')
        return []


def create_user(email: str, password: str, profile: dict = None):
    email = (email or '').strip().lower()
    if db_get_user(email):
        return False
    pw_hash = generate_password_hash(password)
    return db_upsert_user(email, password=pw_hash, profile=profile or {}, dashboard={})


def authenticate_user(email: str, password: str):
    user = db_get_user(email)
    if not user:
        return False
    return check_password_hash(user.get('password', ''), password)

# Enable logging to console
logging.basicConfig(level=logging.INFO)

# ---------- Large health knowledge base (50+ topics) ----------
health_data = {
    "headache": {
        "description": "Pain in the head due to tension, migraine, dehydration or other causes.",
        "causes": ["Stress or tension", "Lack of sleep", "Dehydration", "Eye strain", "Migraine"],
        "solution": [
            "Rest in a quiet, dark room.",
            "Stay hydrated and avoid bright lights.",
            "Use over-the-counter analgesics like paracetamol if appropriate.",
            "See a doctor for sudden severe headaches or neurological symptoms."
        ]
    },
    "fever": {
        "description": "A temporary rise in body temperature often caused by an infection.",
        "causes": ["Infection (viral or bacterial)", "Inflammation", "Heat exhaustion"],
        "solution": [
            "Rest and drink fluids.",
            "Take paracetamol or ibuprofen if appropriate.",
            "Seek medical care if fever is very high or persistent."
        ]
    },
    "cold": {
        "description": "Viral infection of the nose and throat.",
        "causes": ["Rhinovirus", "Weakened immunity"],
        "solution": [
            "Rest and fluids.",
            "Steam inhalation or saline nasal spray for congestion.",
            "Consult doctor if symptoms worsen or persist."
        ]
    },
    "cough": {
        "description": "A reflex to clear airways of irritants or mucus.",
        "causes": ["Upper respiratory infection", "Allergies", "Asthma", "Smoking"],
        "solution": [
            "Drink warm fluids or honey-lemon for comfort (avoid honey for infants).",
            "Avoid smoke and irritants.",
            "See a doctor if cough is persistent (>2 weeks) or has blood."
        ]
    },
    "sore throat": {
        "description": "Irritation or pain in the throat commonly from infections.",
        "causes": ["Viral infection", "Bacterial infection", "Dry air"],
        "solution": [
            "Gargle warm salt water.",
            "Lozenges and warm fluids.",
            "Consult if severe or with high fever."
        ]
    },
    "fatigue": {
        "description": "Persistent tiredness not relieved by rest.",
        "causes": ["Lack of sleep", "Poor diet", "Anemia", "Chronic illness"],
        "solution": [
            "Aim for 7–9 hours of sleep.",
            "Balanced diet and regular exercise.",
            "Consult if unexplained or prolonged."
        ]
    },
    "diabetes": {
        "description": "Condition affecting blood sugar regulation.",
        "causes": ["Insulin resistance", "Genetics"],
        "solution": [
            "Diet management and exercise.",
            "Regular monitoring of blood glucose.",
            "Medication/insulin as prescribed."
        ]
    },
    "hypertension": {
        "description": "High blood pressure which increases cardiovascular risk.",
        "causes": ["High salt intake", "Obesity", "Genetics"],
        "solution": [
            "Reduce salt, maintain healthy weight, exercise.",
            "Regularly monitor blood pressure.",
            "Follow medical therapy if prescribed."
        ]
    },
    "asthma": {
        "description": "Chronic airway inflammation causing wheeze and breathlessness.",
        "causes": ["Allergens", "Cold air", "Smoke", "Exercise"],
        "solution": [
            "Use inhalers as prescribed.",
            "Avoid triggers and monitor peak flow.",
            "Seek urgent help for severe attacks."
        ]
    },
    "depression": {
        "description": "Mood disorder with persistent low mood and loss of interest.",
        "causes": ["Stress", "Trauma", "Biochemical factors"],
        "solution": [
            "Seek counseling or psychotherapy.",
            "Medication if recommended by a clinician.",
            "Social support and regular routine."
        ]
    },
    "anxiety": {
        "description": "Excessive worry or fear that impacts daily life.",
        "causes": ["Stress", "Genetics", "Trauma"],
        "solution": [
            "Relaxation techniques and cognitive therapy.",
            "Medication in moderate/severe cases with a clinician's guidance."
        ]
    },
    "flu": {
        "description": "Influenza — viral infection causing fever, body aches, cough.",
        "causes": ["Influenza viruses (A/B)"],
        "solution": [
            "Rest, fluids, and symptomatic care.",
            "Antivirals if started early and on clinician advice."
        ]
    },
    "migraine": {
        "description": "Severe recurring headache often with nausea and light sensitivity.",
        "causes": ["Hormones", "Certain foods", "Stress"],
        "solution": [
            "Avoid triggers, rest in a dark room.",
            "Use prescribed anti-migraine medication when recommended."
        ]
    },
    "constipation": {
        "description": "Infrequent or hard stools.",
        "causes": ["Low fiber diet", "Dehydration", "Lack of physical activity"],
        "solution": [
            "Increase fiber and fluids.",
            "Regular exercise and consider mild laxatives short-term."
        ]
    },
    "diarrhea": {
        "description": "Loose, watery stools that may lead to dehydration.",
        "causes": ["Infection", "Food intolerance", "Medication"],
        "solution": [
            "Oral rehydration solutions, rest, avoid dairy if lactose intolerant.",
            "Seek help if severe, bloody, or prolonged."
        ]
    },
    "back pain": {
        "description": "Pain in lower or upper back due to muscle, ligament or spinal issues.",
        "causes": ["Poor posture", "Muscle strain", "Disc problems"],
        "solution": [
            "Heat/ice, gentle stretching, posture correction.",
            "Physiotherapy or medical review for persistent pain."
        ]
    },
    "neck pain": {
        "description": "Tension or pain in the neck region.",
        "causes": ["Poor posture", "Injury", "Arthritis"],
        "solution": [
            "Ergonomic adjustments, stretches, analgesics as needed."
        ]
    },
    "heartburn": {
        "description": "A burning sensation from acid reflux.",
        "causes": ["Fatty/spicy foods", "Alcohol", "Obesity"],
        "solution": [
            "Avoid triggers, eat small meals, antacids or PPI if recommended."
        ]
    },
    "insomnia": {
        "description": "Difficulty falling or staying asleep.",
        "causes": ["Stress", "Caffeine", "Irregular schedule"],
        "solution": [
            "Sleep hygiene, limit screens before bed, consider cognitive behavioral therapy for insomnia (CBT-I)."
        ]
    },
    "allergy": {
        "description": "Immune response to harmless substances.",
        "causes": ["Pollen", "Dust", "Food allergens"],
        "solution": [
            "Avoid triggers, use antihistamines, get allergy testing if needed."
        ]
    },
    "ulcer": {
        "description": "Open sore in stomach or duodenum.",
        "causes": ["H. pylori infection", "NSAIDs"],
        "solution": [
            "Acid suppression therapy and treating H. pylori when present."
        ]
    },
    "arthritis": {
        "description": "Inflammation of joints causing pain and limited movement.",
        "causes": ["Age-related wear", "Autoimmune conditions"],
        "solution": [
            "Exercise, weight management, anti-inflammatory treatment."
        ]
    },
    "obesity": {
        "description": "Excess body fat increasing health risk.",
        "causes": ["Diet", "Lack of activity", "Genetics"],
        "solution": [
            "Lifestyle changes, dietician input, consider medical/surgical options if indicated."
        ]
    },
    "sinusitis": {
        "description": "Inflammation of sinuses causing facial pain/pressure.",
        "causes": ["Viral infection", "Allergy"],
        "solution": [
            "Nasal saline, steam, and antibiotics if bacterial infection suspected."
        ]
    },
    "eczema": {
        "description": "Red, itchy skin often due to barrier dysfunction.",
        "causes": ["Dry skin", "Allergic triggers"],
        "solution": [
            "Moisturize regularly and topical steroid creams if prescribed."
        ]
    },
    "acne": {
        "description": "Pimples from clogged hair follicles and bacteria.",
        "causes": ["Hormones", "Excess oil", "Bacteria"],
        "solution": [
            "Topical cleansers, possible oral medications for severe cases."
        ]
    },
    "dehydration": {
        "description": "Insufficient fluids for normal body function.",
        "causes": ["Heat, vomiting, diarrhea", "Poor fluid intake"],
        "solution": [
            "Oral rehydration or IV fluids in severe cases."
        ]
    },
    "bronchitis": {
        "description": "Inflammation of bronchial tubes causing cough.",
        "causes": ["Viral infection", "Smoking"],
        "solution": [
            "Rest, fluids, avoid smoke, seek care if severe."
        ]
    },
    "pneumonia": {
        "description": "Lung infection causing cough, fever and breathing difficulty.",
        "causes": ["Bacteria, viruses"],
        "solution": [
            "Antibiotics for bacterial pneumonia, rest and hydration, hospital care if severe."
        ]
    },
    "malaria": {
        "description": "Parasitic infection transmitted by mosquitoes.",
        "causes": ["Plasmodium species"],
        "solution": [
            "Prompt antimalarial treatment, mosquito avoidance."
        ]
    },
    "typhoid": {
        "description": "Bacterial infection from contaminated food/water.",
        "causes": ["Salmonella typhi"],
        "solution": [
            "Antibiotics and strict food/water hygiene."
        ]
    },
    "hepatitis": {
        "description": "Liver inflammation from viruses or toxins.",
        "causes": ["Hepatitis viruses, alcohol"],
        "solution": [
            "Avoid alcohol, monitor liver function and treat specific cause."
        ]
    },
    "stroke": {
        "description": "Sudden brain injury due to loss of blood supply.",
        "causes": ["Clot or bleeding", "Hypertension"],
        "solution": [
            "Emergency care required (time-sensitive), rehabilitation afterward."
        ]
    },
    "heart attack": {
        "description": "Blocked blood flow to part of the heart muscle.",
        "causes": ["Atherosclerosis", "Clot"],
        "solution": [
            "Emergency care required; long-term risk reduction needed."
        ]
    },
    "kidney stones": {
        "description": "Hard mineral deposits in the urinary tract.",
        "causes": ["Dehydration", "Dietary factors"],
        "solution": [
            "Hydration, pain relief, and urological procedures for large stones."
        ]
    },
    "anemia": {
        "description": "Low haemoglobin or red blood cells causing tiredness.",
        "causes": ["Iron deficiency", "Chronic disease"],
        "solution": [
            "Iron-rich diet, supplements and investigate cause with tests."
        ]
    },
    "food poisoning": {
        "description": "Illness after eating contaminated food.",
        "causes": ["Bacterial toxins", "Viruses"],
        "solution": [
            "Hydration, rest and medical care for severe cases."
        ]
    },
    "obstructive sleep apnea": {
        "description": "Repeated airway collapse during sleep causing pauses.",
        "causes": ["Obesity", "Anatomical airway narrowing"],
        "solution": [
            "Weight loss, CPAP therapy, ENT evaluation."
        ]
    },
    "menstrual cramps": {
        "description": "Painful uterine contractions during periods.",
        "causes": ["Hormonal prostaglandins"],
        "solution": [
            "Heat, analgesics and exercise."
        ]
    },
    "osteoporosis": {
        "description": "Reduced bone density causing fracture risk.",
        "causes": ["Aging", "Low calcium/vit D"],
        "solution": [
            "Calcium/vitamin D, weight-bearing exercises, bone-sparing meds if indicated."
        ]
    },
    "appendicitis": {
        "description": "Inflamed appendix causing severe abdominal pain.",
        "causes": ["Lumen blockage and infection"],
        "solution": [
            "Emergency surgery (appendectomy) usually required."
        ]
    }
}

# ---------- Helper: match topic robustly ----------
def match_topic(message: str):
    message = message.lower()
    # First try exact multi-word topics (substring)
    for topic in health_data:
        if ' ' in topic and topic in message:
            return topic

    # Then try word-boundary matches for single-word topics
    for topic in health_data:
        if ' ' not in topic:
            pattern = r'\b' + re.escape(topic) + r'\b'
            if re.search(pattern, message):
                return topic

    return None

# Simple symptom -> possible conditions mapping for inference
symptom_map = {
    "fever": ["fever", "temperature", "hot", "chills"],
    "cough": ["cough", "phlegm", "sputum"],
    "breath": ["breath", "shortness", "dyspnea", "wheeze"],
    "headache": ["headache", "migraine", "head pain"],
    "stomach": ["stomach", "abdomen", "abdominal", "nausea", "vomit", "diarrhea"],
    "rash": ["rash", "itch", "skin", "eczema", "acne"],
    "pain": ["pain", "ache", "sore"],
}

inference_map = {
    "fever": ["fever", "flu", "pneumonia", "malaria", "typhoid"],
    "cough": ["cough", "bronchitis", "pneumonia", "asthma"],
    "breath": ["asthma", "pneumonia", "heart failure"],
    "headache": ["headache", "migraine", "hypertension"],
    "stomach": ["food poisoning", "appendicitis", "diarrhea", "constipation"],
    "rash": ["eczema", "allergy", "acne"],
    "pain": ["back pain", "neck pain", "heartburn", "menstrual cramps"],
}

def search_wikipedia(query: str):
    api_url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "format": "json",
        "srlimit": 1,
        "utf8": 1,
    }
    try:
        headers = {
            "User-Agent": "MediMindBot/1.0 (https://example.com)"
        }
        response = requests.get(api_url, params=params, headers=headers, timeout=8)
        response.raise_for_status()
        results = response.json().get("query", {}).get("search", [])
        if not results:
            return None

        title = results[0]["title"]
        page_params = {
            "action": "query",
            "prop": "extracts|pageimages|info",
            "exintro": 1,
            "explaintext": 1,
            "piprop": "thumbnail",
            "pithumbsize": 600,
            "inprop": "url",
            "titles": title,
            "format": "json",
            "utf8": 1,
        }
        page_resp = requests.get(api_url, params=page_params, headers=headers, timeout=8)
        page_resp.raise_for_status()
        page_data = page_resp.json().get("query", {}).get("pages", {})
        page = next(iter(page_data.values()), {})
        summary = page.get("extract", "")
        if not summary:
            return None

        image_url = page.get("thumbnail", {}).get("source")
        full_url = page.get("fullurl") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
        return {
            "title": title,
            "summary": summary,
            "image_url": image_url,
            "url": full_url,
        }
    except Exception as exc:
        logging.exception("Wikipedia search failed")
        return None


def parse_iso_duration(duration: str) -> str:
    if not duration:
        return "0:00"
    total_seconds = 0
    hours = minutes = seconds = 0
    match = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration)
    if not match:
        return duration
    if match.group(1):
        hours = int(match.group(1))
    if match.group(2):
        minutes = int(match.group(2))
    if match.group(3):
        seconds = int(match.group(3))
    total_seconds = hours * 3600 + minutes * 60 + seconds
    if hours:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


def search_youtube_videos(query: str, category: str = None):
    api_key = os.environ.get("YOUTUBE_API_KEY")
    category_query = f"{query} {category}" if category else query
    if api_key:
        try:
            search_url = "https://www.googleapis.com/youtube/v3/search"
            search_params = {
                "part": "snippet",
                "q": category_query,
                "type": "video",
                "maxResults": 8,
                "key": api_key,
            }
            search_resp = requests.get(search_url, params=search_params, timeout=10)
            search_resp.raise_for_status()
            items = search_resp.json().get("items", [])
            if not items:
                return []

            video_ids = [item["id"]["videoId"] for item in items if item.get("id", {}).get("videoId")]
            details_url = "https://www.googleapis.com/youtube/v3/videos"
            details_params = {
                "part": "snippet,contentDetails",
                "id": ",".join(video_ids),
                "key": api_key,
            }
            details_resp = requests.get(details_url, params=details_params, timeout=10)
            details_resp.raise_for_status()
            details = {item["id"]: item for item in details_resp.json().get("items", [])}

            videos = []
            for item in items:
                vid = item.get("id", {}).get("videoId")
                if not vid or vid not in details:
                    continue
                info = details[vid]
                videos.append({
                    "id": vid,
                    "title": info["snippet"]["title"],
                    "channel": info["snippet"]["channelTitle"],
                    "thumbnail": info["snippet"]["thumbnails"]["high"]["url"],
                    "duration": parse_iso_duration(info["contentDetails"]["duration"]),
                })
            return videos
        except Exception:
            logging.exception("YouTube API search failed")

    # Fallback sample results
    sample_videos = [
        {
            "id": "dQw4w9WgXcQ",
            "title": "Gentle morning yoga for wellness",
            "channel": "Health Flow",
            "thumbnail": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
            "duration": "8:12",
        },
        {
            "id": "3GwjfUFyY6M",
            "title": "Quick stress relief breathing exercises",
            "channel": "Wellness Lab",
            "thumbnail": "https://i.ytimg.com/vi/3GwjfUFyY6M/hqdefault.jpg",
            "duration": "5:02",
        },
        {
            "id": "M7lc1UVf-VE",
            "title": "Nutrition tips for a healthy day",
            "channel": "Nutrition Studio",
            "thumbnail": "https://i.ytimg.com/vi/M7lc1UVf-VE/hqdefault.jpg",
            "duration": "7:45",
        },
    ]
    return sample_videos


@app.route('/videos/search')
def videos_search():
    query = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()
    if not query:
        return jsonify({"videos": []})
    videos = search_youtube_videos(query, category)
    return jsonify({"videos": videos})


def open_browser(host: str, port: int):
    url = f"http://{host}:{port}/"
    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in chrome_paths:
        if os.path.exists(path):
            try:
                webbrowser.register("chrome_custom", None, webbrowser.BackgroundBrowser(path))
                webbrowser.get("chrome_custom").open(url)
                return
            except Exception:
                pass
    webbrowser.open(url)

@app.route("/")
def home():
    return render_template("index.html", active_page='home')

@app.route("/chatbot")
def chatbot():
    return render_template("index.html")

@app.route("/stats")
def stats():
    return render_template("index.html")

@app.route("/videos")
def videos():
    return render_template("index.html")

@app.route("/routine")
def routine():
    return render_template("index.html")

@app.route("/login")
def login():
    return render_template("index.html")


@app.route('/auth/register', methods=['GET', 'POST'])
def auth_register():
    if request.method == 'GET':
        return render_template('register.html', active_page='login')
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '')
    confirm = request.form.get('confirm', '')
    if not email or not password or password != confirm:
        flash('Invalid registration details', 'error')
        return redirect(url_for('auth_register'))
    created = create_user(email, password)
    if not created:
        flash('User already exists', 'error')
        return redirect(url_for('auth_register'))
    session['user'] = email.lower()
    return redirect(url_for('dashboard'))


@app.route('/auth/login', methods=['POST'])
def auth_login():
    email = request.form.get('email', '').strip().lower()
    password = request.form.get('password', '')
    if authenticate_user(email, password):
        session['user'] = email
        return redirect(url_for('dashboard'))
    flash('Invalid credentials', 'error')
    return redirect(url_for('login'))


@app.route('/auth/logout')
def auth_logout():
    session.pop('user', None)
    return redirect(url_for('home'))


@app.route('/auth/google')
def auth_google():
    # Placeholder for Google OAuth. In production, implement OAuth2 flow
    # using a library like `authlib` and set GOOGLE_CLIENT_ID/SECRET.
    flash('Google sign-in not configured. Use email/password for now.', 'info')
    return redirect(url_for('login'))


def require_auth_json():
    """Return (email, response) where response is an error response if unauthenticated."""
    user = session.get('user')
    if not user:
        return None, (jsonify({'error': 'authentication required'}), 401)
    return user, None


@app.route('/api/profile', methods=['GET', 'POST'])
def api_profile():
    """Get or update the current user's profile. Requires session login."""
    user_email, err = require_auth_json()
    if err:
        return err
    user = db_get_user(user_email) or {}
    if request.method == 'GET':
        profile = user.get('profile', {})
        return jsonify({'profile': profile})

    # POST - update profile JSON
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify({'error': 'invalid json'}), 400

    allowed = {'age', 'weight', 'height', 'gender', 'goals', 'medical_conditions', 'daily_habits'}
    profile = user.get('profile', {}) or {}
    if isinstance(data, dict):
        for k, v in data.items():
            if k in allowed:
                profile[k] = v

    # save back into DB
    success = db_upsert_user(user_email, profile=profile)
    if not success:
        return jsonify({'error': 'failed to save profile'}), 500
    return jsonify({'profile': profile})


@app.route('/api/dashboard', methods=['GET', 'POST'])
def api_dashboard():
    """Get or update per-user dashboard trackers (weight history, sleep, water, calories).
    Stores tracker rows in the normalized entries table.
    """
    user_email, err = require_auth_json()
    if err:
        return err

    user = db_get_user(user_email) or {}
    if request.method == 'GET':
        entries = get_user_entries(user_email)
        dashboard = {
            'weight_history': [],
            'sleep_history': [],
            'water_history': [],
            'calories_history': [],
            'water': {},
            'sleep': {},
            'calories': {},
        }
        for entry in entries:
            if entry['entry_type'] == 'weight':
                dashboard['weight_history'].append({'date': entry['entry_date'], 'weight': entry['value']})
            elif entry['entry_type'] == 'sleep':
                dashboard['sleep_history'].append({'date': entry['entry_date'], 'hours': entry['value']})
            elif entry['entry_type'] == 'water':
                dashboard['water_history'].append({'date': entry['entry_date'], 'liters': entry['value']})
            elif entry['entry_type'] == 'calories':
                dashboard['calories_history'].append({'date': entry['entry_date'], 'kcal': entry['value']})

        if dashboard['water_history']:
            dashboard['water']['today'] = dashboard['water_history'][-1]['liters']
        if dashboard['sleep_history']:
            dashboard['sleep']['last_night'] = dashboard['sleep_history'][-1]['hours']
        if dashboard['calories_history']:
            dashboard['calories']['today'] = dashboard['calories_history'][-1]['kcal']

        profile = user.get('profile', {}) or {}
        bmi = None
        try:
            weight = float(profile.get('weight'))
            height_cm = float(profile.get('height'))
            if height_cm > 0:
                h_m = height_cm / 100.0
                bmi = round(weight / (h_m * h_m), 1)
        except Exception:
            bmi = None
        return jsonify({'dashboard': dashboard, 'profile': profile, 'bmi': bmi})

    # POST: write dashboard tracker values as entries
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify({'error': 'invalid json'}), 400

    if not isinstance(data, dict):
        return jsonify({'error': 'invalid payload'}), 400

    today = str(date.today())
    if 'weight' in data and data['weight'] is not None:
        try:
            upsert_entry(user_email, 'weight', today, float(data['weight']))
        except Exception:
            logging.exception('Failed to save weight entry')
    if 'water' in data and isinstance(data['water'], dict) and data['water'].get('today') is not None:
        try:
            upsert_entry(user_email, 'water', today, float(data['water']['today']))
        except Exception:
            logging.exception('Failed to save water entry')
    if 'sleep' in data and isinstance(data['sleep'], dict) and data['sleep'].get('last_night') is not None:
        try:
            upsert_entry(user_email, 'sleep', today, float(data['sleep']['last_night']))
        except Exception:
            logging.exception('Failed to save sleep entry')
    if 'calories' in data and isinstance(data['calories'], dict) and data['calories'].get('today') is not None:
        try:
            upsert_entry(user_email, 'calories', today, float(data['calories']['today']))
        except Exception:
            logging.exception('Failed to save calories entry')

    # optional legacy fields
    if 'water' in data and not isinstance(data['water'], dict) and data['water'] is not None:
        try:
            upsert_entry(user_email, 'water', today, float(data['water']))
        except Exception:
            logging.exception('Failed to save water entry')
    if 'sleep' in data and not isinstance(data['sleep'], dict) and data['sleep'] is not None:
        try:
            upsert_entry(user_email, 'sleep', today, float(data['sleep']))
        except Exception:
            logging.exception('Failed to save sleep entry')
    if 'calories' in data and not isinstance(data['calories'], dict) and data['calories'] is not None:
        try:
            upsert_entry(user_email, 'calories', today, float(data['calories']))
        except Exception:
            logging.exception('Failed to save calories entry')

    return api_dashboard()

@app.route("/dashboard")
def dashboard():
    return render_template("index.html")

@app.route("/get", methods=["POST"])
def chatbot_response():
    try:
        # Try parsing JSON safely
        data = request.get_json(silent=True)
        if data is None:
            # fallback in case content-type header missing
            raw = request.data.decode('utf-8', errors='ignore')
            try:
                data = json.loads(raw) if raw else {}
            except Exception:
                data = {}

        user_message = (data.get("message") or "").strip().lower()
        logging.info("User message: %s", user_message)

        if not user_message:
            return jsonify({"response": "Please type a health question or symptom to get started."})

        # 1) Try to match known topic
        topic = match_topic(user_message)
        if topic:
            info = health_data[topic]
            wiki_info = search_wikipedia(topic)
            # Build plain-text safe response
            reply = f"{topic.title()}\n\nDescription: {info['description']}\n\n"
            reply += "Possible causes: " + ", ".join(info["causes"]) + "\n\n"
            reply += "Suggested solutions:\n- " + "\n- ".join(info["solution"])
            response_data = {
                "response": reply,
                "wiki_title": wiki_info["title"] if wiki_info else None,
                "wiki_url": wiki_info["url"] if wiki_info else None,
                "wiki_image": wiki_info["image_url"] if wiki_info else None,
            }
            return jsonify(response_data)

        # 2) If no exact topic, try simple inference from symptom keywords
        suggested_conditions = set()
        for symptom_key, keywords in symptom_map.items():
            for kw in keywords:
                if kw in user_message:
                    suggested_conditions.update(inference_map.get(symptom_key, []))

        wiki_info = search_wikipedia(user_message)
        logging.info("Wiki lookup for '%s': %s", user_message, bool(wiki_info))
        if wiki_info:
            return jsonify({
                "response": (
                    f"Issue: {wiki_info['title']}\n\n"
                    f"Overview: {wiki_info['summary']}\n\n"
                    "Solution: Use this information as a starting point, and consult a qualified healthcare professional for diagnosis and care recommendations."
                ),
                "wiki_title": wiki_info["title"],
                "wiki_url": wiki_info["url"],
                "wiki_image": wiki_info["image_url"],
            })

        if suggested_conditions:
            suggestions = ", ".join(sorted(suggested_conditions))
            reply = (
                "Based on the symptoms you described, possible conditions to consider include: "
                f"{suggestions}.\n\nThis is not a diagnosis. Please consult a healthcare professional for an accurate assessment."
            )
            return jsonify({"response": reply})

        fallback = (
            "I don't have detailed info for that exact query yet. "
            "Try asking about specific symptoms or common topics such as 'fever', 'headache', 'cough', 'diabetes', or 'back pain'."
        )
        return jsonify({"response": fallback})

    except Exception as e:
        # Log the full error on the server for debugging
        logging.exception("Error while handling /get")
        # Return a safe message to the frontend
        return jsonify({"response": "⚠️ Server error occurred. Please check server logs."}), 500

if __name__ == "__main__":
    # Make debug/host/port configurable via environment variables so
    # running in development vs production is explicit and predictable.

    debug_env = os.environ.get("FLASK_DEBUG", None)
    if debug_env is None:
        # default to development behaviour when not set
        debug = True
    else:
        debug = debug_env in ("1", "true", "True")

    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5001"))

    # Open the app in Chrome automatically once the server is ready.
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not debug:
        threading.Timer(1.2, lambda: open_browser(host, port)).start()

    # When debug is enabled, use the reloader; otherwise disable it
    app.run(host=host, port=port, debug=debug, use_reloader=debug)
