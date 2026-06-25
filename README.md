# SmartSpend — AI-Powered Expense Tracker 💰

> A portfolio-quality, full-stack personal finance web app with AI-generated spending insights, budget tracking, and Indian bank SMS parsing. Built for a Google SWE internship application.

---

## ✨ Features

| Feature | Description |
|---|---|
| **Expense Tracking** | Log expenses with title, amount (₹ INR), category, type (Need/Want), date, and notes |
| **7 Categories** | Food, Transport, Entertainment, Education, Health, Shopping, Other |
| **Dashboard Charts** | Donut (Needs vs Wants), Bar (by Category), Line (Daily last 30 days) — all via Chart.js |
| **Budget Tracking** | Set monthly limits per category; progress bars turn orange at 80%, red when over |
| **AI Insights** | Groq API (llama3-8b-8192) analyses your spending and returns: overspending alerts, 3 saving tips, month-end prediction, and needs/wants rating |
| **SMS Auto-Fill** | Paste a bank debit SMS → amount and date are auto-filled using regex |
| **Expense History** | Filterable table by category, month, and type with running total |
| **Dark Theme** | Sleek dark UI (#0f0f0f background, #00d4aa teal accent) using Google Inter font |
| **Zero npm** | Pure HTML + Vanilla JS + Chart.js CDN — no Node.js, no build step |

---

## 🚀 How to Run

### 1. Clone / navigate to the project

```bash
cd "SmartSpend — AI-Powered Expense Tracker"
```

### 2. Create and activate a virtual environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set your Groq API key (optional — app works without it)

```bash
# Windows (PowerShell)
$env:GROQ_API_KEY = "gsk_your_key_here"

# macOS / Linux
export GROQ_API_KEY="gsk_your_key_here"
```

### 5. Start the server

```bash
uvicorn main:app --reload --port 8000
```

### 6. Open in browser

```
http://localhost:8000
```

The interactive API docs are available at:
```
http://localhost:8000/docs
```

---

## 🤖 Getting a Free Groq API Key

1. Go to **[https://console.groq.com](https://console.groq.com)**
2. Sign up for a free account (no credit card required)
3. Navigate to **API Keys** in the left sidebar
4. Click **Create API Key** and copy your key
5. Set it as the `GROQ_API_KEY` environment variable (see Step 4 above)
6. Click **"✨ Get AI Insights"** on the Dashboard tab

The free tier gives you generous rate limits for personal use. The app uses the `llama3-8b-8192` model.

---

## 📱 SMS Parse Feature

The **Add Expense** tab includes an SMS auto-fill section. You can paste a raw bank SMS message and the app will automatically extract the debit amount and fill in the form.

### Supported SMS Formats

| Bank | Example SMS |
|---|---|
| **SBI** | `INR 500.00 debited from your SBI account` |
| **HDFC** | `Rs.1,200 has been debited from HDFC Bank AC` |
| **ICICI** | `Your ICICI Bank account has been debited with INR 750` |
| **Axis** | `Axis Bank: INR 300.00 debited` |
| **Kotak** | `Kotak Bank: INR 800.00 debited` |
| **Generic** | Any SMS containing `INR XXXX debited` or `Rs XXXX debited` |

The regex patterns handle Indian number formatting (commas as thousands separators) and are case-insensitive. The endpoint is `POST /sms-parse` and accepts `{"sms_text": "..."}`.

---

## 🏗️ Project Structure

```
SmartSpend — AI-Powered Expense Tracker/
├── main.py           # FastAPI app — all API routes + SMS parsing logic
├── db.py             # SQLite schema + all DB operations (context-managed)
├── models.py         # Pydantic v2 request/response schemas with validation
├── ai_insights.py    # Groq API integration — prompt engineering + response
├── static/
│   └── index.html    # Full SPA — HTML + CSS + JS in one file
├── requirements.txt  # Pinned production dependencies
└── README.md
```

---

## 🔌 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/expenses` | Add a new expense |
| `GET` | `/expenses` | List expenses (`?category=Food&month=2026-06&type=need`) |
| `DELETE` | `/expenses/{id}` | Delete an expense |
| `GET` | `/stats` | Dashboard statistics (totals, charts, budgets) |
| `POST` | `/budgets` | Set/update a monthly budget |
| `GET` | `/budgets` | List budgets for current month |
| `POST` | `/sms-parse` | Parse bank SMS to extract amount |
| `POST` | `/ai-insights` | Get Groq AI spending analysis |

Full interactive docs: `http://localhost:8000/docs`

---

## 🗄️ Database

SQLite database file `smartspend.db` is created automatically in the project root on first run. No setup needed.

**Tables:**
- `expenses` — All expense records
- `budgets` — Monthly category budgets (one per category/month)

---

## 📸 Screenshot Descriptions

1. **Dashboard** — Dark hero card showing ₹ total this month, teal donut chart (Needs vs Wants), coloured bar chart (by category), gradient-filled line chart (daily 30-day trend), budget progress bars with colour-coded warnings
2. **Add Expense** — Clean form with Need/Want toggle pill, category dropdown, date picker, and SMS paste section below
3. **History** — Sortable table with colour-coded type badges (teal = Need, amber = Want), category pills, and delete buttons; filter bar at top
4. **Budgets** — Left panel form to set limits, right panel shows all budgets as progress cards with red highlight when over limit
5. **AI Insights** — Card with gradient "Get AI Insights" button; response shows as pre-formatted text with numbered sections

---

## 🛠️ Tech Stack

- **Backend**: Python 3.11+, FastAPI 0.115, Uvicorn, SQLite3 (stdlib)
- **Validation**: Pydantic v2
- **AI**: Groq SDK → llama3-8b-8192
- **Frontend**: Vanilla HTML5 + CSS3 + JavaScript (ES2022)
- **Charts**: Chart.js 4.4 (CDN)
- **Font**: Inter (Google Fonts CDN)

---

*Built with ❤️ as a portfolio project for a Google SWE internship application.*
