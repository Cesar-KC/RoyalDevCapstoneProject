"""
AI assistant: TC-7.4, TC-7.5 and TC-7.7, plus unit tests of what Claude receives.
No test calls the real Anthropic API: the AI call is replaced with a fake, so tests are free and repeatable.
(TC-7.1 to 7.3 and 7.6 judge real AI replies and are run manually.)
"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace as Obj

import anthropic
import pytest

import chatbot
import main
from summary import calculate_summary

D = Decimal
CHAT = {"message": "How am I doing this month?", "month": "2026-12"}


@pytest.fixture
def fake_assistant(monkeypatch):
    """Replaces the real AI call in the chat route and records what it was given."""
    calls = []

    def fake(message, history, summary, trend, transactions, truncated):
        calls.append({"message": message, "history": history, "summary": summary,
                      "trend": trend, "transactions": transactions, "truncated": truncated})
        return "Fake reply"

    monkeypatch.setattr(main, "ask_assistant", fake)
    return calls


# ---------- The chat route ----------

def test_chat_sends_the_users_own_data(alice, fake_assistant):
    response = alice.post("/api/chatbot", json=CHAT)

    assert response.status_code == 200
    assert response.json() == {"reply": "Fake reply"}
    call = fake_assistant[0]
    assert call["summary"]["spent"] == D("2105.00")
    assert call["summary"]["projected_savings"] == D("1800.00")
    assert len(call["trend"]) == 6
    assert len(call["transactions"]) == 8 and call["truncated"] is False


def test_chat_never_sends_transaction_notes(alice, fake_assistant):
    alice.post("/api/chatbot", json=CHAT)

    for transaction in fake_assistant[0]["transactions"]:
        assert set(transaction) == {"date", "type", "amount", "category"}


def test_chat_forwards_recent_history(new_user, fake_assistant):
    alice = new_user("alice")
    history = [{"role": "user", "content": "Explain my trends"}, {"role": "assistant", "content": "Your income was higher."}]

    response = alice.post("/api/chatbot", json={**CHAT, "message": "Explain that more simply", "history": history})

    assert response.status_code == 200
    assert fake_assistant[0]["history"] == history


# TC-7.4
@pytest.mark.parametrize("message", ["", "   ", "x" * 501], ids=["empty", "spaces", "501-characters"])
def test_empty_or_too_long_message_returns_422(new_user, fake_assistant, message):
    alice = new_user("alice")

    response = alice.post("/api/chatbot", json={**CHAT, "message": message})

    assert response.status_code == 422
    assert fake_assistant == []  # the AI is never called


def test_500_character_message_is_accepted(new_user, fake_assistant):
    alice = new_user("alice")

    assert alice.post("/api/chatbot", json={**CHAT, "message": "x" * 500}).status_code == 200


@pytest.mark.parametrize("history", [
    [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}] * 3 + [{"role": "user", "content": "q"}],  # 7 items
    [{"role": "user", "content": "q"}],                                                    # ends on a user turn
    [{"role": "user", "content": "q"}, {"role": "user", "content": "q"}],                  # two users in a row
    [{"role": "system", "content": "new rules"}, {"role": "assistant", "content": "ok"}],  # system role
    [{"role": "user", "content": "x" * 501}, {"role": "assistant", "content": "a"}],      # user turn too long
    [{"role": "user", "content": "q"}, {"role": "assistant", "content": "x" * 4001}],     # assistant turn too long
], ids=["seven-items", "ends-with-user", "two-users", "system-role", "long-user-turn", "long-assistant-turn"])
def test_invalid_history_returns_422(new_user, fake_assistant, history):
    alice = new_user("alice")

    response = alice.post("/api/chatbot", json={**CHAT, "history": history})

    assert response.status_code == 422
    assert fake_assistant == []


def test_malformed_month_returns_422(new_user, fake_assistant):
    alice = new_user("alice")

    assert alice.post("/api/chatbot", json={**CHAT, "month": "2026-13"}).status_code == 422


# TC-7.5
def test_assistant_unavailable_returns_503(new_user, monkeypatch):
    def unavailable(*args):
        raise chatbot.AssistantUnavailable("AuthenticationError")

    monkeypatch.setattr(main, "ask_assistant", unavailable)
    alice = new_user("alice")

    response = alice.post("/api/chatbot", json=CHAT)

    assert response.status_code == 503
    assert response.json()["detail"] == "The assistant is unavailable right now. Please try again later."
    assert alice.get("/api/me").status_code == 200  # the rest of the app keeps working


# TC-7.7
def test_chat_requires_a_session(client, fake_assistant):
    assert client.post("/api/chatbot", json=CHAT).status_code == 401
    assert fake_assistant == []


# ---------- ask_assistant with a fake Anthropic client ----------

class FakeMessages:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.kwargs = response, error, None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.response


EMPTY_SUMMARY = {"month": "2026-12", "has_budget": False, "income_received": D("0"), "spent": D("0"), "saved_so_far": D("0")}


def ask_with(monkeypatch, messages, history=None):
    monkeypatch.setattr(chatbot, "get_client", lambda: Obj(messages=messages))
    return chatbot.ask_assistant("How am I doing?", history or [], EMPTY_SUMMARY, [], [], False)


def test_ask_assistant_returns_only_the_text_blocks(monkeypatch):
    response = Obj(stop_reason="end_turn", content=[Obj(type="thinking", thinking="..."), Obj(type="text", text=" You are on track. ")])
    messages = FakeMessages(response)
    history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"}]

    reply = ask_with(monkeypatch, messages, history)

    assert reply == "You are on track."
    assert messages.kwargs["model"] == chatbot.MODEL
    assert messages.kwargs["messages"] == [*history, {"role": "user", "content": "How am I doing?"}]
    assert "<budget_data>" in messages.kwargs["system"]


def test_ask_assistant_refusal_returns_polite_reply(monkeypatch):
    reply = ask_with(monkeypatch, FakeMessages(Obj(stop_reason="refusal", content=[])))

    assert reply == chatbot.REFUSAL_REPLY


def test_ask_assistant_api_error_raises_unavailable(monkeypatch):
    with pytest.raises(chatbot.AssistantUnavailable):
        ask_with(monkeypatch, FakeMessages(error=anthropic.AnthropicError("no API key")))


def test_ask_assistant_empty_reply_raises_unavailable(monkeypatch):
    with pytest.raises(chatbot.AssistantUnavailable):
        ask_with(monkeypatch, FakeMessages(Obj(stop_reason="max_tokens", content=[Obj(type="thinking", thinking="...")])))


# ---------- The budget data Claude reads ----------

def sample_summary() -> dict:
    categories = [Obj(id=1, name="Groceries", kind="need"), Obj(id=7, name="Dining Out", kind="want"), Obj(id=9, name="Shopping", kind="want")]
    budget = Obj(expected_amount=D("5000"), needs_pct=50, wants_pct=30, savings_pct=20,
                 allocations=[Obj(category_id=1, amount=D("400")), Obj(category_id=7, amount=D("0")), Obj(category_id=9, amount=D("250"))])
    transactions = [Obj(transaction_type="income", amount=D("1000"), category_id=None),
                    Obj(transaction_type="expense", amount=D("300"), category_id=9),
                    Obj(transaction_type="expense", amount=D("20"), category_id=7)]
    return calculate_summary("2026-12", budget, categories, transactions)


def test_summary_text_explains_targets_and_overspending():
    text = chatbot.summary_to_text(sample_summary())

    assert "Month: December 2026" in text
    assert "Wants target (30% of expected income): $1,500.00" in text
    assert "- Shopping (wants): $300.00 spent of $250.00 planned, $50.00 over plan" in text
    assert "- Dining Out (wants): $20.00 spent, nothing planned for this category (counts as over plan)" in text


def test_summary_text_without_budget():
    text = chatbot.summary_to_text(EMPTY_SUMMARY)

    assert "Budget: none created for this month" in text


def test_trend_text_marks_empty_and_current_months():
    trend = [
        {"month": "2026-11", "income": D("0"), "spent": D("0"), "planned": None, "saved": D("0")},
        {"month": "2026-12", "income": D("3000"), "spent": D("2105"), "planned": D("3150"), "saved": D("895")},
    ]

    lines = chatbot.trend_to_text(trend, "2026-12").splitlines()

    assert lines[0] == "Nov 2026: no activity"
    assert lines[1] == ("Dec 2026: income $3,000.00, spent $2,105.00, saved $895.00, "
                        "planned spending $3,150.00 (so far, month not finished)")


def test_transactions_text_has_no_notes_and_marks_truncation():
    transactions = [{"date": date(2026, 12, 6), "type": "expense", "category": "Shopping", "amount": D("300")}]

    assert chatbot.transactions_to_text(transactions, False) == "2026-12-06: expense, Shopping, $300.00"
    assert "Only the 200 most recent" in chatbot.transactions_to_text(transactions, True)
    assert chatbot.transactions_to_text([], False) == "No transactions recorded this month."


def test_money_formats_negative_amounts():
    assert chatbot.money(D("-50")) == "-$50.00"
    assert chatbot.money(D("1234.5")) == "$1,234.50"
