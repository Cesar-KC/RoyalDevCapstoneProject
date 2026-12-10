# RoyalDev Capstone – Budget App

A full-stack personal budgeting application built as a senior capstone project at UMKC (Commerce Bank Personal Finance & Budgeting Assistant).

Users can register, log in, create a monthly budget with a plan and category allocations, record income and expenses, compare their plan with actual spending, see their spending and monthly trends in charts, and ask an AI assistant about their budget.

**Live demo:** https://royal-budget.vercel.app. It needs the backend and ngrok running on the host laptop (see [Running the Live Demo](#running-the-live-demo)).

**How to use the app:** see the [User Guide](docs/RoyalDev_User_Guide.pdf).


## Features

- **Accounts and sessions:** register, log in and log out. Sessions use a secure cookie and expire after 12 hours (NIST 800-63B AAL2).
- **Monthly budget:** set the expected income for the month, choose a plan (Balanced 50/30/20, Save more 40/20/40, Essentials 60/20/20) and split needs and wants across categories. Warnings show when the plan goes over a target, but never block saving.
- **Plan vs. actual:** the Budget page shows spending and remaining amounts per category, income received, budget used and projected savings for the month.
- **Transactions:** record income or expenses with an Expense/Income toggle, and browse each month's history.
- **Dashboard (Home):** the current month's budget, this month's recent transactions, and two charts:
  - **Monthly Trend:** income vs. spending over the last 6 months.
  - **Spending by Category:** planned vs. spent for each category this month, with overspending in red.
- **AI assistant:** a chat panel powered by Claude Haiku that answers questions about the user's own budget, transactions and trends. Replies are plain text and not financial advice.
- **Account:** view name, username, email and member-since date, and change the password.


## Tech Stack

| Layer    | Technology                                                        |
|----------|-------------------------------------------------------------------|
| Frontend | React (Vite), JavaScript, React Router, Tailwind CSS v4, Recharts |
| Backend  | Python, FastAPI, SQLAlchemy, Pydantic, bcrypt                     |
| AI       | Anthropic API (Claude Haiku) via the `anthropic` Python SDK       |
| Database | MySQL                                                             |
| Testing  | pytest, pytest-cov, FastAPI TestClient                            |

Tested with Python 3.13, Node.js 24 and MySQL 9.6.


## Project Structure

```
RoyalDevCapstoneProject/
├── back-end/                  FastAPI application
│   ├── main.py                App setup, CORS and all API routes
│   ├── database.py            Database connection
│   ├── models.py              SQLAlchemy models (database tables)
│   ├── schemas.py             Pydantic schemas (request/response shapes and validation)
│   ├── security.py            Session token creation, hashing and expiry
│   ├── summary.py             Monthly summary, 6-month trend and transactions for the assistant
│   ├── chatbot.py             AI prompt rules, user context and the Claude call
│   ├── tests/                 Automated tests (pytest)
│   ├── pytest.ini             pytest settings
│   ├── .coveragerc            Coverage settings
│   ├── requirements.txt
│   ├── requirements-dev.txt   requirements.txt plus the test tools
│   └── .env.example           Template for local settings
├── front-end/                 React app (Vite)
│   ├── vite.config.js         Tailwind plugin and the /api proxy to the backend
│   ├── vercel.json            Forwards /api to the ngrok tunnel, everything else to the app
│   └── src/
│       ├── main.jsx                     Entry point
│       ├── App.jsx                      Routes
│       ├── index.css                    Tailwind
│       ├── Navbar.jsx                   Navigation bar
│       ├── AssistantPanel.jsx           AI assistant chat panel
│       ├── LoginPage.jsx
│       ├── RegisterPage.jsx
│       ├── DashboardPage.jsx            Home: budget card, recent transactions, charts
│       ├── TrendChart.jsx               Monthly Trend chart
│       ├── SpendingByCategoryChart.jsx  Spending by Category chart
│       ├── BudgetPage.jsx               Create and view a month's budget
│       ├── TransactionsPage.jsx         Add transactions and browse history
│       ├── ProfilePage.jsx              Account details and password change
│       └── budgetMath.js                Budget page calculations
├── database/
│   └── schema.sql             Creates the database, all tables and seed categories
└── docs/                      Project documents (see Documentation below)
```


## Setup

### 1. Database

Run `database/schema.sql` as an admin user (e.g., root) in MySQL Workbench. It creates the `db_budget_app` database, six tables (`users`, `sessions`, `categories`, `budgets`, `budget_allocations`, `transactions`) and seeds 14 categories.

> **Development only:** the script drops and recreates every table, so all existing data is lost each time it runs.

Then create a restricted user for the app (replace the password):

```sql
CREATE USER 'budget_app_user'@'localhost' IDENTIFIED BY 'your-password';
GRANT SELECT, INSERT, UPDATE, DELETE ON db_budget_app.* TO 'budget_app_user'@'localhost';
```

### 2. Backend

```bash
cd back-end
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

- Set `DB_PASSWORD` to the password from step 1. Leave `APP_ENV=development` for local work.
- Set `ANTHROPIC_API_KEY` to your own key from the Anthropic Console (set a spending limit there). Without a key, the rest of the app works and the assistant replies that it's unavailable (`503`).

Never commit `.env` or share your API key.

### 3. Frontend

```bash
cd front-end
npm install
```


## Running the App Locally

Use two terminals:

| Terminal | Commands | URL |
|----------|----------|-----|
| Backend  | `cd back-end` → `source .venv/bin/activate` → `fastapi dev main.py` | http://127.0.0.1:8000 |
| Frontend | `cd front-end` → `npm run dev` | http://localhost:5173 |

Open the app at **http://localhost:5173**. The Vite dev server forwards every `/api` request to the backend, so the browser sees one address and the session cookie works.

Everything runs offline except the AI assistant, which needs an internet connection to reach the Anthropic API.

Interactive API docs (Swagger) are at http://127.0.0.1:8000/docs. To call protected endpoints there, run `POST /api/login` on that page first.


## Running the Live Demo

The live demo uses a thin deployment: the React app is hosted on Vercel, and the backend and database stay on the host laptop, reached through an ngrok tunnel.

```
Browser → royal-budget.vercel.app (Vercel) → /api/* → ngrok tunnel → FastAPI on 127.0.0.1:8000 → MySQL
                                                                     FastAPI → Anthropic API (assistant only)
```

On the host laptop, use two terminals:

| Terminal | Commands |
|----------|----------|
| Backend  | `cd back-end` → `source .venv/bin/activate` → `APP_ENV=production fastapi run main.py --host 127.0.0.1 --port 8000` |
| Tunnel   | `ngrok http http://localhost:8000 --url https://swapping-election-espresso.ngrok-free.dev` |

If the backend moves off ngrok, update the address in `front-end/vercel.json` and remove the ngrok header block in `front-end/src/main.jsx`.


## Testing

The automated tests cover the backend: accounts and sessions, budgets, transactions, the summary math, data ownership, security settings, the AI endpoint (with a fake AI, so no API credit is used) and the account page. They run against a separate test database and never touch `db_budget_app`.

**One-time setup:** create `db_budget_app_test` from a copy of `database/schema.sql` (change its two `db_budget_app` lines to `db_budget_app_test`), then give the app's user access:

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON db_budget_app_test.* TO 'budget_app_user'@'localhost';
```

**Run the tests:**

```bash
cd back-end
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest --cov --cov-report=term-missing
```

Current result: 127 passed, 98% backend coverage.

Manual test cases, results and incidents are in the [Test Plan](docs/RoyalDev_Test_Plan.pdf), [Test Specification](docs/RoyalDev_Test_Specification.pdf) and [Test Report](docs/RoyalDev_Test_Report.pdf).


## API Endpoints

All endpoints except register and login require a valid session cookie; otherwise they return `401`.

| Method | Path | Description | Responses |
|--------|------|-------------|-----------|
| POST | `/api/register` | Create a new user | 201 Created, 409 Duplicate, 422 Invalid input |
| POST | `/api/login` | Log in and start a session (sets the cookie) | 200 OK, 401 Invalid credentials, 422 Invalid input |
| GET | `/api/me` | Get the logged-in user | 200 OK, 401 |
| POST | `/api/me/password` | Change the password; logs out the user's other sessions | 204 No Content, 400 Wrong or unchanged password, 401, 422 |
| POST | `/api/logout` | End the session and clear the cookie | 204 No Content |
| GET | `/api/categories` | List all categories | 200 OK, 401 |
| GET | `/api/budgets?month=YYYY-MM` | Get the budget for a month, with allocations | 200 OK, 401, 404 No budget, 422 |
| POST | `/api/budgets` | Create the budget for a month, with allocations | 201 Created, 401, 409 Already exists, 422 |
| GET | `/api/transactions?month=YYYY-MM` | List a month's transactions, newest first | 200 OK, 401, 422 |
| POST | `/api/transactions` | Record an income or expense | 201 Created, 401, 422 |
| GET | `/api/summary?month=YYYY-MM` | A month's plan vs. actual per category, with savings figures (Spending by Category chart) | 200 OK, 401, 422 |
| GET | `/api/summary/trend?month=YYYY-MM` | Income, spending, plan and savings for the 6 months ending with `month` (Monthly Trend chart) | 200 OK, 401, 422 |
| POST | `/api/chatbot` | Ask the AI assistant a question (message up to 500 characters, optional recent history) | 200 OK, 401, 422, 503 Assistant unavailable |


## Documentation

| Document | What it covers |
|----------|----------------|
| [User Guide](docs/RoyalDev_User_Guide.pdf) | How to use every page of the app |
| [Project Charter](docs/RoyalDev_ProjectCharter_v1.0.pdf) | Goals, scope, stakeholders and resources |
| [Project Plan](docs/RoyalDev_ProjectPlan_v1.0.pdf) | Sprints, schedule, staffing and risks |
| [Requirements](docs/RoyalDev_ProjectRequirements_v1.0.pdf) | Functional and nonfunctional requirements, business rules |
| [Use Cases](docs/RoyalDev_UseCases.pdf) | Use case descriptions |
| [System Architecture](docs/RoyalDev_SystemArchitecture_v1.0.pdf) | Components, data flow and security design |
| [Database Schema](docs/RoyalDev_DB_Schema_v1.0.pdf) | Tables, keys and relationships |
| [Test Plan](docs/RoyalDev_Test_Plan.pdf) | Testing approach, environment and pass/fail criteria |
| [Test Specification](docs/RoyalDev_Test_Specification.pdf) | Test cases, test data and requirements traceability |
| [Test Report](docs/RoyalDev_Test_Report.pdf) | Test results, incidents and known limitations |
| [Team Effort Estimation](docs/RoyalDev_Team_Effort_Estimation.pdf) | Roles, responsibilities and effort by member |
| [Jira Export](docs/RoyalDev_Jira_Export_RBA.csv) | All Jira tasks and stories |
| [OWASP ZAP Report](docs/RoyalDev_OWASP_ZAP_Report.pdf) | Final security scan results |


## Roadmap

- [x] User registration and login
- [x] Sessions (secure cookie, 12-hour expiry (NIST 800-63B AAL2), logout)
- [x] Monthly budget creation with plans and category allocations
- [x] Income and expense transactions
- [x] Plan vs. actual on the budget page and dashboard
- [x] Styling with Tailwind (matching the Figma designs)
- [x] AI budgeting assistant
- [x] Data visualization (charts)
- [x] Account page (profile and password change)
- [x] Thin deployment
- [x] Automated testing
- [x] OWASP ZAP security scan and fixes


## Future Development

**Crucial:**

- **Edit a budget plan.** Budgets can't be changed after they're created. If a user plans $0 for a category and then spends in it, that category (and its group) shows as over plan in the budget page and the charts, even when the group is under its target. Editing the plan is the proper fix, and it would make the charts and analysis much clearer.

**Budgets and categories:**

- Handle unplanned spending more gently (compare group totals with the plan's target, or label $0-planned categories as "Unplanned" instead of red).
- Custom categories (add, rename, archive), plus "Other needs" and "Other wants" categories.
- Edit and delete transactions, and scheduled (recurring) payments.
- Block future-dated transactions.
- Move the budget page to `/api/summary` so all budget math lives in one place.

**Charts:**

- Trend range options (3 months, 1 year, 2 years) and better scaling.

**AI assistant:**

- A daily usage limit per user.

**Accounts:**

- Edit name and email, sign out of all devices, delete account, and password reset.
- Session inactivity timeout (log out after 30 minutes of inactivity).
- Dark mode and other accessibility and customization options.

**Technical:**

- A navigation menu for phone screens.
- Limited Sign-in attempts
- Cloud hosting (Docker on a cloud provider) instead of the laptop and ngrok.
