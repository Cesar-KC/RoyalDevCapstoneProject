from datetime import date, datetime

from decimal import Decimal
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator, model_validator

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_]+$")
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    name: str
    email: EmailStr
    created_at: datetime

class UserLogin(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=72)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)  # same rules as UserCreate.password


class AllocationIn(BaseModel):
    category_id: int
    amount: int = Field(ge=0, le=1_000_000_000)


class AllocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_id: int
    amount: int

class BudgetCreate(BaseModel):
    month: str = Field(pattern=MONTH_PATTERN) #month format check
    expected_amount: int = Field(ge=1, le=1_000_000_000) # amount check
    plan: Literal["balanced", "save_more", "essentials"] #only these plans accepted
    allocations: list[AllocationIn] = Field(default_factory=list)

class BudgetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    month: str = Field(validation_alias="budget_month")
    expected_amount: int
    needs_pct: int
    wants_pct: int
    savings_pct: int
    created_at: datetime
    allocations: list[AllocationOut]

    @field_validator("month", mode="before")
    @classmethod
    def format_month(cls, value: date) -> str:
        return value.strftime("%Y-%m")
    
class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: str

class TransactionCreate(BaseModel):
    transaction_type: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, le=1_000_000_000, max_digits=12, decimal_places=2)
    category_id: int
    description: str | None = Field(default=None, max_length=255) #can be null, defaults to None
    transaction_date: date


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_type: str
    amount: float
    category_id: int | None
    description: str | None
    transaction_date: date
    created_at: datetime




# --- AI assistant schemas (POST /api/chatbot) ---

CHAT_HISTORY_MAX = 6  # last 3 exchanges (user + assistant)
CHAT_USER_MAX_LENGTH = 500
CHAT_ASSISTANT_MAX_LENGTH = 4000


class ChatTurn(BaseModel):
    # One earlier message in the open chat, sent back by the browser
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CHAT_ASSISTANT_MAX_LENGTH)]

    @model_validator(mode="after")
    def check_user_length(self):
        if self.role == "user" and len(self.content) > CHAT_USER_MAX_LENGTH:
            raise ValueError(f"user turns must be at most {CHAT_USER_MAX_LENGTH} characters")
        return self


class ChatRequest(BaseModel):
    # Spaces are trimmed first, so "   " counts as empty and is rejected
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CHAT_USER_MAX_LENGTH)]
    month: str = Field(pattern=MONTH_PATTERN)  # the user's local month, e.g. "2026-11"
    history: list[ChatTurn] = Field(default_factory=list, max_length=CHAT_HISTORY_MAX)  # oldest first

    @model_validator(mode="after")
    def check_history_order(self):
        # user, assistant, user, assistant... so the new message is the next user turn
        if len(self.history) % 2 != 0 or any(
            turn.role != ("user" if i % 2 == 0 else "assistant") for i, turn in enumerate(self.history)
        ):
            raise ValueError("history must alternate user/assistant, starting with user and ending with assistant")
        return self


class ChatResponse(BaseModel):
    reply: str



# --- Budget summaries schemas(GET /api/summary, GET /api/summary/trend) ---

class CategorySummaryOut(BaseModel):
    id: int
    name: str
    planned: float
    spent: float
    remaining: float


class GroupSummaryOut(BaseModel):
    planned: float
    spent: float
    remaining: float
    categories: list[CategorySummaryOut]


class SummaryOut(BaseModel):
    month: str
    has_budget: bool
    income_received: float
    spent: float
    saved_so_far: float
    # Only filled in when the month has a budget; null otherwise
    needs_pct: int | None = None
    wants_pct: int | None = None
    savings_pct: int | None = None
    expected_income: float | None = None
    planned_spending: float | None = None
    planned_savings: float | None = None
    budget_left: float | None = None
    projected_savings: float | None = None
    needs: GroupSummaryOut | None = None
    wants: GroupSummaryOut | None = None


class TrendPointOut(BaseModel):
    month: str               # "2026-11"
    income: float            # income received that month
    spent: float             # expenses that month
    planned: float | None    # planned spending; null when the month has no budget
    saved: float             # income - spent