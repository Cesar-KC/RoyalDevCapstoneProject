import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from "recharts";

// Shared looks (same values as the dashboard cards)
const NAVY = "text-[#1b2559]";
const cardClass = "h-full rounded-3xl border border-slate-200 bg-white p-6 shadow-xl shadow-slate-200/60";
const linkClass = "text-sm font-semibold text-[#3563e3] hover:underline";

const PLANNED_COLOR = "#cbd5e1"; // slate-300
const SPENT_COLOR = "#3563e3"; // app blue
const OVER_COLOR = "#dc2626"; // red-600

// Long names are shortened only on small screens, where they would overlap
const NARROW_SCREEN = "(max-width: 639px)";
const SHORT_NAMES = { Transportation: "Transport.", Entertainment: "Entertain." };

function shortName(name) {
  if (SHORT_NAMES[name]) return SHORT_NAMES[name];
  return name.length > 10 ? `${name.slice(0, 9)}.` : name;
}

function formatDollars(amount) {
  return amount.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

// Short axis labels: 1800 -> "$1.8K"
function compactDollars(amount) {
  return `$${amount.toLocaleString("en-US", { notation: "compact" })}`;
}

// True while the screen is phone-sized; updates if the window is resized
function useIsNarrowScreen() {
  const [narrow, setNarrow] = useState(() => window.matchMedia(NARROW_SCREEN).matches);
  useEffect(() => {
    const query = window.matchMedia(NARROW_SCREEN);
    const handleChange = (event) => setNarrow(event.matches);
    query.addEventListener("change", handleChange);
    return () => query.removeEventListener("change", handleChange);
  }, []);
  return narrow;
}

function LegendItem({ colorClass, label }) {
  return (
    <span className="flex items-center gap-2">
      <span className={`h-3 w-3 rounded-sm ${colorClass}`} />
      {label}
    </span>
  );
}

// This month's planned vs. spent for each category, from GET /api/summary
function SpendingByCategoryChart({ summary, failed }) {
  const narrow = useIsNarrowScreen();

  const header = (
    <div className="flex items-start justify-between">
      <h2 className={`text-xl ${NAVY}`}>Spending by Category</h2>
      {summary?.has_budget && (
        <Link to="/budget" className={linkClass}>
          View budget
        </Link>
      )}
    </div>
  );

  if (failed) {
    return (
      <section className={cardClass}>
        {header}
        <p className="mt-4 text-slate-500">Could not load your spending. Please try again.</p>
      </section>
    );
  }

  if (!summary?.has_budget) {
    return (
      <section className={cardClass}>
        {header}
        {/* The budget card above already has the "Create your budget" button */}
        <p className="mt-4 text-slate-500">Create a budget to see spending by category.</p>
      </section>
    );
  }

  // Needs first, then wants; skip categories with nothing planned and nothing spent
  const rows = [...summary.needs.categories, ...summary.wants.categories].filter(
    (category) => category.planned > 0 || category.spent > 0
  );

  if (rows.length === 0) {
    return (
      <section className={cardClass}>
        {header}
        <p className="mt-4 text-slate-500">Nothing planned or spent yet this month.</p>
      </section>
    );
  }

  return (
    <section className={cardClass}>
      {header}
      <div className="mt-6">
        <ResponsiveContainer width="100%" height={240}>
          <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={2}>
            <CartesianGrid vertical={false} stroke="#e2e8f0" />
            <XAxis
              dataKey="name"
              interval={0}
              tickFormatter={(name) => (narrow ? shortName(name) : name)}
              tickLine={false}
              axisLine={{ stroke: "#cbd5e1" }}
              tick={{ fontSize: narrow ? 11 : 13, fill: "#1b2559" }}
            />
            <YAxis
              tickFormatter={compactDollars}
              width={56}
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 12, fill: "#64748b" }}
            />
            <Tooltip formatter={(value, name) => [formatDollars(value), name]} cursor={{ fill: "#f1f5f9" }} />
            <Bar dataKey="planned" name="Planned" fill={PLANNED_COLOR} radius={[4, 4, 0, 0]} maxBarSize={32} />
            <Bar dataKey="spent" name="Spent" fill={SPENT_COLOR} radius={[4, 4, 0, 0]} maxBarSize={32}>
              {/* Each spent bar turns red when that category is over its plan */}
              {rows.map((category) => (
                <Cell key={category.id} fill={category.spent > category.planned ? OVER_COLOR : SPENT_COLOR} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Our own legend, so it can include "Over plan" */}
      <div className="mt-3 flex flex-wrap items-center justify-center gap-6 text-sm text-slate-600">
        <LegendItem colorClass="bg-slate-300" label="Planned" />
        <LegendItem colorClass="bg-[#3563e3]" label="Spent" />
        <LegendItem colorClass="bg-red-600" label="Over plan" />
      </div>
    </section>
  );
}

export default SpendingByCategoryChart;