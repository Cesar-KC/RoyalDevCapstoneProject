import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import Navbar from "./Navbar";

const AMOUNT_PATTERN = /^\d+(\.\d{1,2})?$/; // e.g. 12, 12.5, 12.49
const RECENT_COUNT = 3; // History rows shown before "Show all"

// Shared looks (same values as the other pages)
const NAVY = "text-[#1b2559]";
const cardClass = "rounded-3xl border border-slate-200 bg-white p-6 shadow-xl shadow-slate-200/60";
const inputClass =
  "w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-slate-900 outline-none focus:border-blue-500 focus:ring-4 focus:ring-blue-100";
const labelClass = "text-sm font-semibold text-slate-700";
const arrowButtonClass =
  "flex h-10 w-10 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 shadow-sm transition hover:text-slate-900";
const pillGroupClass = "inline-flex rounded-full border border-slate-200 bg-slate-50 p-1";
const pillClass = "rounded-full px-4 py-1.5 text-sm font-semibold transition";
const pillIdleClass = "text-slate-600 hover:text-slate-900";

// Per-type looks
const TYPE_STYLE = {
  income: {
    label: "Income",
    sign: "+",
    icon: "bg-emerald-50 text-emerald-700",
    pill: "bg-emerald-600 text-white shadow-sm",
    button: "bg-emerald-600 shadow-emerald-500/30 hover:bg-emerald-700",
    amount: "text-emerald-600",
  },
  expense: {
    label: "Expense",
    sign: "−",
    icon: "bg-red-50 text-red-600",
    pill: "bg-[#3563e3] text-white shadow-sm",
    button: "bg-[#3563e3] shadow-blue-500/30 hover:bg-[#2b54cc]",
    amount: NAVY,
  },
};

// History filter choices
const FILTERS = [
  { value: "all", label: "All", empty: "No transactions this month." },
  { value: "income", label: "Income", empty: "No income this month." },
  { value: "expense", label: "Expenses", empty: "No expenses this month." },
];

// "2026-10" for the user's local month
function currentMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

// "2026-10-29" for the user's local day
function today() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

// shiftMonth("2026-12", 1) -> "2027-01"
function shiftMonth(month, delta) {
  const [year, monthNumber] = month.split("-").map(Number);
  const shifted = new Date(year, monthNumber - 1 + delta, 1);
  return `${shifted.getFullYear()}-${String(shifted.getMonth() + 1).padStart(2, "0")}`;
}

function monthLabel(month) {
  const [year, monthNumber] = month.split("-").map(Number);
  return new Date(year, monthNumber - 1, 1).toLocaleString("en-US", {
    month: "long",
    year: "numeric",
  });
}

function formatDollars(amount) {
  return amount.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

function emptyForm() {
  return {
    amount: "",
    categoryId: "",
    description: "",
    transactionDate: today(),
  };
}

// Newest date first; same day -> most recently added first (matches the API)
function sortNewestFirst(list) {
  return [...list].sort((a, b) =>
    a.transaction_date === b.transaction_date
      ? b.id - a.id
      : b.transaction_date.localeCompare(a.transaction_date)
  );
}

// One "add" form. The Expense | Income toggle sets the type and which categories are offered.
function AddTransactionCard({ categories, month, onSaved }) {
  const navigate = useNavigate();
  const [type, setType] = useState("expense");
  const [form, setForm] = useState(emptyForm());
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);

  const categoryOptions = categories.filter((category) =>
    type === "income" ? category.kind === "income" : category.kind !== "income"
  );

  // Switching type: the chosen category belongs to the other type, so clear it (keep the rest)
  function handleTypeChange(nextType) {
    if (nextType === type) return;
    setType(nextType);
    setForm({ ...form, categoryId: "" });
    setMessage("");
  }

  function handleChange(event) {
    const { name, value } = event.target;
    setForm({ ...form, [name]: value });
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setMessage("");

    const amount = Number(form.amount);
    if (!AMOUNT_PATTERN.test(form.amount) || amount <= 0 || amount > 1_000_000_000) {
      setMessage("Enter an amount greater than $0 with at most 2 decimals.");
      return;
    }
    if (form.categoryId === "") {
      setMessage("Choose a category.");
      return;
    }

    setSaving(true);
    try {
      const response = await fetch("/api/transactions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          transaction_type: type,
          amount: form.amount, // sent as text ("52.37") so the server keeps it exact
          category_id: Number(form.categoryId),
          description: form.description,
          transaction_date: form.transactionDate,
        }),
      });

      if (response.status === 201) {
        const saved = await response.json();
        const savedMonth = saved.transaction_date.slice(0, 7);
        onSaved(saved);
        setMessage(
          savedMonth === month
            ? "Transaction added."
            : `Transaction added to ${monthLabel(savedMonth)}.`
        );
        // Keep the date (handy for entering several), clear the rest
        setForm({ ...emptyForm(), transactionDate: form.transactionDate });
      } else if (response.status === 401) {
        navigate("/login", { replace: true });
      } else if (response.status === 422) {
        setMessage("Please check the amount, category, and date.");
      } else {
        setMessage("Something went wrong. Please try again.");
      }
    } catch {
      setMessage("Could not reach the server. Is the backend running?");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className={cardClass}>
      <h2 className={`text-xl ${NAVY}`}>Add transaction</h2>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <span className={labelClass}>Transaction type:</span>
        <div className={pillGroupClass} role="group" aria-label="Transaction type">
          {["expense", "income"].map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={type === option}
              onClick={() => handleTypeChange(option)}
              className={`${pillClass} ${type === option ? TYPE_STYLE[option].pill : pillIdleClass}`}
            >
              {TYPE_STYLE[option].label}
            </button>
          ))}
        </div>
      </div>

      {/* One row on wide screens, two columns on tablets, stacked on phones */}
      <form
        onSubmit={handleSubmit}
        className="mt-5 grid items-end gap-4 md:grid-cols-2 xl:grid-cols-[1fr_1.4fr_1fr_1.6fr_auto]"
      >
        <label className="flex flex-col gap-2">
          <span className={labelClass}>Amount ($)</span>
          <input
            type="number"
            name="amount"
            min="0.01"
            step="0.01"
            value={form.amount}
            onChange={handleChange}
            required
            className={inputClass}
          />
        </label>

        <label className="flex flex-col gap-2">
          <span className={labelClass}>Category</span>
          <select
            name="categoryId"
            value={form.categoryId}
            onChange={handleChange}
            required
            className={inputClass}
          >
            <option value="">Choose a category</option>
            {categoryOptions.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-2">
          <span className={labelClass}>Date</span>
          <input
            type="date"
            name="transactionDate"
            value={form.transactionDate}
            onChange={handleChange}
            required
            className={inputClass}
          />
        </label>

        <label className="flex flex-col gap-2">
          <span className={labelClass}>Notes (optional)</span>
          <input
            type="text"
            name="description"
            maxLength={255}
            value={form.description}
            onChange={handleChange}
            className={inputClass}
          />
        </label>

        <button
          type="submit"
          disabled={saving}
          className={`rounded-xl px-6 py-3 text-sm font-semibold text-white shadow-lg transition disabled:opacity-60 md:col-span-2 xl:col-span-1 ${TYPE_STYLE[type].button}`}
        >
          {saving ? "Saving..." : "Add"}
        </button>
      </form>

      {message && <p className="mt-3 text-sm text-slate-600">{message}</p>}
    </section>
  );
}

// All of the month's transactions in one list: 3 most recent, "Show all" expands and scrolls
function HistoryCard({ transactions, loading, categoryNames }) {
  const [filter, setFilter] = useState("all");
  const [expanded, setExpanded] = useState(false);

  const filtered =
    filter === "all" ? transactions : transactions.filter((t) => t.transaction_type === filter);
  const visible = expanded ? filtered : filtered.slice(0, RECENT_COUNT);
  const emptyText = FILTERS.find((option) => option.value === filter).empty;

  return (
    <section className={cardClass}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h2 className={`text-xl ${NAVY}`}>History</h2>
        <div className={pillGroupClass} role="group" aria-label="Filter history">
          {FILTERS.map((option) => (
            <button
              key={option.value}
              type="button"
              aria-pressed={filter === option.value}
              onClick={() => setFilter(option.value)}
              className={`${pillClass} ${
                filter === option.value ? `bg-white shadow-sm ${NAVY}` : pillIdleClass
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-4 border-t border-slate-100">
        {loading ? (
          <p className="py-6 text-center text-sm text-slate-500">Loading...</p>
        ) : filtered.length === 0 ? (
          <p className="py-6 text-center text-sm text-slate-500">{emptyText}</p>
        ) : (
          // Expanded: about 15 rows tall, then the list scrolls inside the card
          <ul className={`divide-y divide-slate-100 ${expanded ? "max-h-[45rem] overflow-y-auto pr-2" : ""}`}>
            {visible.map((t) => {
              const style = TYPE_STYLE[t.transaction_type];
              return (
                <li key={t.id} className="flex items-center gap-4 py-3">
                  <span
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg font-semibold ${style.icon}`}
                  >
                    {style.sign}
                  </span>
                  {/* min-w-0 lets this column shrink, so long notes can be cut with "…" */}
                  <p className="min-w-0 flex-1 truncate" title={t.description || undefined}>
                    <span className={`font-semibold ${NAVY}`}>
                      {categoryNames.get(t.category_id) ?? "Uncategorized"}
                    </span>
                    {t.description && <span className="text-slate-500"> · {t.description}</span>}
                  </p>
                  <div className="flex shrink-0 flex-col items-end sm:flex-row sm:items-center sm:gap-6">
                    <p className={`whitespace-nowrap font-semibold ${style.amount}`}>
                      {style.sign}
                      {formatDollars(t.amount)}
                    </p>
                    <p className="whitespace-nowrap text-sm text-slate-500 sm:w-24 sm:text-right">
                      {t.transaction_date}
                    </p>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {!loading && filtered.length > RECENT_COUNT && (
        <div className="mt-4 flex justify-center">
          <button
            type="button"
            onClick={() => setExpanded(!expanded)}
            className="rounded-xl border border-slate-200 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 shadow-sm transition hover:text-slate-900"
          >
            {expanded ? "Show less" : `Show all (${filtered.length})`}
          </button>
        </div>
      )}
    </section>
  );
}

function Stat({ label, value, valueClass }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</p>
      <p className={`mt-2 text-2xl font-semibold tracking-tight ${valueClass}`}>{value}</p>
    </div>
  );
}

function TransactionsPage() {
  const navigate = useNavigate();

  const [month, setMonth] = useState(currentMonth());
  const [categories, setCategories] = useState([]);
  const [transactions, setTransactions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");

  // Categories: load once
  useEffect(() => {
    async function loadCategories() {
      try {
        const response = await fetch("/api/categories");
        if (response.status === 401) {
          navigate("/login", { replace: true });
          return;
        }
        if (response.status === 200) {
          setCategories(await response.json());
        } else {
          setMessage("Could not load categories. Please try again.");
        }
      } catch {
        setMessage("Could not reach the server. Is the backend running?");
      }
    }
    loadCategories();
  }, [navigate]);

  // Transactions: load again whenever the month changes
  useEffect(() => {
    let ignore = false;

    async function loadTransactions() {
      setLoading(true);
      try {
        const response = await fetch(`/api/transactions?month=${month}`);
        if (ignore) return;
        if (response.status === 401) {
          navigate("/login", { replace: true });
          return;
        }
        if (response.status === 200) {
          const data = await response.json();
          if (!ignore) setTransactions(data);
        } else {
          setMessage("Could not load transactions. Please try again.");
        }
      } catch {
        if (!ignore) setMessage("Could not reach the server. Is the backend running?");
      }
      if (!ignore) setLoading(false);
    }

    loadTransactions();
    return () => {
      ignore = true;
    };
  }, [month, navigate]);

  // Called by the form after a successful save
  function handleSaved(saved) {
    if (saved.transaction_date.slice(0, 7) === month) {
      setTransactions((current) => sortNewestFirst([saved, ...current]));
    }
  }

  const categoryNames = new Map(categories.map((category) => [category.id, category.name]));
  const incomeTotal = transactions
    .filter((t) => t.transaction_type === "income")
    .reduce((sum, t) => sum + t.amount, 0);
  const expenseTotal = transactions
    .filter((t) => t.transaction_type === "expense")
    .reduce((sum, t) => sum + t.amount, 0);
  const net = Math.round((incomeTotal - expenseTotal) * 100) / 100;

  // Net activity: green "+" when positive, red "−" when negative, plain at zero
  let netDisplay = { text: formatDollars(0), className: NAVY };
  if (net > 0) netDisplay = { text: `+${formatDollars(net)}`, className: "text-emerald-600" };
  if (net < 0) netDisplay = { text: `−${formatDollars(-net)}`, className: "text-red-600" };

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar />

      <main className="mx-auto max-w-[1536px] px-6 pb-12 lg:px-10">
        <h1 className={`mt-2 text-4xl font-medium tracking-tight ${NAVY}`}>Transactions</h1>

        <div className="mt-6 flex items-center gap-3">
          <button
            type="button"
            onClick={() => setMonth(shiftMonth(month, -1))}
            className={arrowButtonClass}
            aria-label="Previous month"
          >
            ←
          </button>
          <h2 className={`min-w-44 text-center text-lg font-semibold ${NAVY}`}>{monthLabel(month)}</h2>
          <button
            type="button"
            onClick={() => setMonth(shiftMonth(month, 1))}
            className={arrowButtonClass}
            aria-label="Next month"
          >
            →
          </button>
        </div>

        <div className="mt-6 grid gap-6 sm:grid-cols-3">
          <Stat label="Income" value={formatDollars(incomeTotal)} valueClass={NAVY} />
          <Stat label="Expenses" value={formatDollars(expenseTotal)} valueClass={NAVY} />
          <Stat label="Net activity" value={netDisplay.text} valueClass={netDisplay.className} />
        </div>

        {message && <p className="mt-6 text-sm text-slate-700">{message}</p>}

        <div className="mt-6 flex flex-col gap-6">
          <AddTransactionCard categories={categories} month={month} onSaved={handleSaved} />
          {/* key={month}: a new month starts collapsed on "All" */}
          <HistoryCard
            key={month}
            transactions={transactions}
            loading={loading}
            categoryNames={categoryNames}
          />
        </div>
      </main>
    </div>
  );
}

export default TransactionsPage;