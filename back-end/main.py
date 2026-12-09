import bcrypt
from datetime import date

from fastapi import Depends, FastAPI, HTTPException, status, Response, Cookie, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import SessionLocal
from models import User, UserSession, UserBudget, Category, BudgetAllocation, Transaction

from security import new_session_token, hash_token, session_expiry, SESSION_LIFETIME, utc_now, IS_PRODUCTION, COOKIE_SECURE
from chatbot import ask_assistant, AssistantUnavailable
from schemas import UserCreate, UserOut, UserLogin, PasswordChange, BudgetCreate, BudgetOut, CategoryOut, TransactionCreate, TransactionOut, MONTH_PATTERN, ChatRequest, ChatResponse, SummaryOut, TrendPointOut
from summary import build_month_summary, build_trend, list_month_transactions



# IF ran in production, hide the interactive docs 
app = FastAPI(
    title="Budget App API",
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)



# Security headers on every backend response (ZAP findings), headers for production security, skips docs which are dev only
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
}
DOCS_PATHS = ("/docs", "/redoc")


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith(DOCS_PATHS):
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
    return response



PLAN_SPLITS = {
    "balanced": (50, 30, 20),
    "save_more": (40, 20, 40),
    "essentials": (60, 20, 20),
}



def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    session_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> User:
    
    not_authenticated = HTTPException(status_code=401, detail="Not authenticated")

    if session_token is None:
        raise not_authenticated

    user_session = db.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(session_token))
    )
    if (
        user_session is None
        or user_session.is_revoked
        or user_session.expires_at <= utc_now()
    ):
        raise not_authenticated

    user = db.get(User, user_session.user_id)
    if user is None:
        raise not_authenticated
    return user


def month_to_date(month: str) -> date:
    return date.fromisoformat(f"{month}-01")

def next_month(first_day: date) -> date:
    if first_day.month == 12:
        return date(first_day.year + 1, 1, 1)
    return date(first_day.year, first_day.month + 1, 1)




@app.post("/api/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.username == user_in.username)):
        raise HTTPException(status_code=409, detail="Username already taken")
    if db.scalar(select(User).where(User.email == user_in.email)):
        raise HTTPException(status_code=409, detail="Email already registered")

    password_bytes = user_in.password.encode("utf-8")
    if len(password_bytes) > 72:
        raise HTTPException(status_code=422, detail="Password is too long")
    password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")

    user = User(
        username=user_in.username,
        name=user_in.name,
        email=user_in.email,
        password_hash=password_hash,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username or email already registered")
    db.refresh(user)
    return user


@app.post("/api/login", response_model=UserOut, status_code=status.HTTP_200_OK)
def login(user_in: UserLogin, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == user_in.username))

    if user is None or not bcrypt.checkpw(
        user_in.password.encode("utf-8"),
        user.password_hash.encode("utf-8"),
    ):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = new_session_token()
    db.add(UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=session_expiry(),
    ))
    db.commit()

    response.set_cookie(
        key="session_token",
        value=token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,  # True when APP_ENV=production (HTTPS only)
    )
    return user


@app.get("/api/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@app.post("/api/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    password_in: PasswordChange,
    session_token: str | None = Cookie(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 400, not 401: a wrong current password must not look like an expired session
    if not bcrypt.checkpw(
        password_in.current_password.encode("utf-8"),
        current_user.password_hash.encode("utf-8"),
    ):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    new_bytes = password_in.new_password.encode("utf-8")
    if len(new_bytes) > 72:
        raise HTTPException(status_code=422, detail="Password is too long")
    if bcrypt.checkpw(new_bytes, current_user.password_hash.encode("utf-8")):
        raise HTTPException(status_code=400, detail="New password must be different from the current one")

    current_user.password_hash = bcrypt.hashpw(new_bytes, bcrypt.gensalt()).decode("utf-8")
    current_user.updated_at = utc_now()

    # Log out every other session; this browser stays logged in
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == current_user.id,
            UserSession.token_hash != hash_token(session_token),
            UserSession.is_revoked.is_(False),
        )
        .values(is_revoked=True)
    )
    db.commit()


@app.post("/api/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    session_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    if session_token is not None:
        user_session = db.scalar(
            select(UserSession).where(UserSession.token_hash == hash_token(session_token))
        )
        if user_session is not None and not user_session.is_revoked:
            user_session.is_revoked = True
            db.commit()

    response.delete_cookie(
        key="session_token",
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,  # True when APP_ENV=production (HTTPS only)
    )


@app.get("/api/budgets", response_model=BudgetOut)
def get_budget(
    month: str = Query(pattern=MONTH_PATTERN),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    budget = db.scalar(
        select(UserBudget).where(
            UserBudget.user_id == current_user.id,
            UserBudget.budget_month == month_to_date(month),
        )
    )
    if budget is None:
        raise HTTPException(status_code=404, detail="No budget for this month")
    return budget


@app.post("/api/budgets", response_model=BudgetOut, status_code=status.HTTP_201_CREATED)
def create_budget(
    budget_in: BudgetCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    budget_month = month_to_date(budget_in.month)

    existing = db.scalar(
        select(UserBudget).where(
            UserBudget.user_id == current_user.id,
            UserBudget.budget_month == budget_month,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="A budget already exists for this month")

    allowed_ids = set(
        db.scalars(select(Category.id).where(Category.kind.in_(["need", "want"]))).all()
    )
    amounts = {}
    for allocation in budget_in.allocations:
        if allocation.category_id not in allowed_ids:
            raise HTTPException(
                status_code=422,
                detail=f"Category {allocation.category_id} can't be allocated",
            )
        if allocation.category_id in amounts:
            raise HTTPException(
                status_code=422,
                detail=f"Category {allocation.category_id} appears more than once",
            )
        amounts[allocation.category_id] = allocation.amount

    needs_pct, wants_pct, savings_pct = PLAN_SPLITS[budget_in.plan]
    budget = UserBudget(
        user_id=current_user.id,
        budget_month=budget_month,
        expected_amount=budget_in.expected_amount,
        needs_pct=needs_pct,
        wants_pct=wants_pct,
        savings_pct=savings_pct,
        allocations=[
            BudgetAllocation(category_id=category_id, amount=amounts.get(category_id, 0))
            for category_id in sorted(allowed_ids)
        ],
    )
    db.add(budget)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A budget already exists for this month")
    db.refresh(budget)
    return budget


@app.get("/api/categories", response_model=list[CategoryOut])
def list_categories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.scalars(select(Category).order_by(Category.id)).all()


@app.get("/api/transactions", response_model=list[TransactionOut])
def list_transactions(
    month: str = Query(pattern=MONTH_PATTERN),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    start = month_to_date(month)
    return db.scalars(
        select(Transaction)
        .where(
            Transaction.user_id == current_user.id,
            Transaction.transaction_date >= start,
            Transaction.transaction_date < next_month(start),
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
    ).all()


@app.post("/api/transactions", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    transaction_in: TransactionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category = db.get(Category, transaction_in.category_id)
    allowed_kinds = ["income"] if transaction_in.transaction_type == "income" else ["need", "want"]
    if category is None or category.kind not in allowed_kinds:
        raise HTTPException(status_code=422, detail="Category doesn't match the transaction type")

    description = (transaction_in.description or "").strip() or None

    transaction = Transaction(
        user_id=current_user.id,
        category_id=category.id,
        amount=transaction_in.amount,
        description=description,
        transaction_type=transaction_in.transaction_type,
        transaction_date=transaction_in.transaction_date,
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    
    return transaction

#AI chatbout request
@app.post("/api/chatbot", response_model=ChatResponse)
def chat(
    chat_in: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # The user comes from the session cookie, so the assistant only ever sees their own budget
    summary = build_month_summary(db, current_user.id, chat_in.month)
    trend = build_trend(db, current_user.id, chat_in.month)
    transactions, truncated = list_month_transactions(db, current_user.id, chat_in.month)
    history = [turn.model_dump() for turn in chat_in.history]  # plain {"role", "content"} dicts

    try:
        reply = ask_assistant(chat_in.message, history, summary, trend, transactions, truncated)
    except AssistantUnavailable as error:
        # Log what failed, never the user's message
        print(f"Assistant unavailable for user {current_user.id}: {error}")
        raise HTTPException(
            status_code=503,
            detail="The assistant is unavailable right now. Please try again later.",
        )

    return {"reply": reply}


#--- Data Visualisation(trends, spending by category) ---
@app.get("/api/summary", response_model=SummaryOut)
def get_summary(
    month: str = Query(pattern=MONTH_PATTERN),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # One month in full detail; feeds the spending-by-category chart
    return build_month_summary(db, current_user.id, month)


@app.get("/api/summary/trend", response_model=list[TrendPointOut])
def get_trend(
    month: str = Query(pattern=MONTH_PATTERN),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # The last 6 months ending with `month` (the user's current local month)
    return build_trend(db, current_user.id, month)