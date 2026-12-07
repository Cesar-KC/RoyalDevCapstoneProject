import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

// Shared looks (same values as the dashboard cards)
const NAVY = "text-[#1b2559]";
const cardClass = "h-full rounded-3xl border border-slate-200 bg-white p-8 shadow-xl shadow-slate-200/60";

const INCOME_COLOR = "#059669"; // emerald-600
const SPENT_COLOR = "#3563e3"; // app blue
const MIN_ACTIVE_MONTHS = 2; // fewer than this and a trend line says nothing useful

function formatDollars(amount) {
  return amount.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

// Short axis labels: 4500 -> "$4.5K"
function compactDollars(amount) {
  return `$${amount.toLocaleString("en-US", { notation: "compact" })}`;
}

// "2026-07" -> "Jul", "Jul 2026" or "July 2026"
function monthName(month, options) {
  const [year, monthNumber] = month.split("-").map(Number);
  return new Date(year, monthNumber - 1, 1).toLocaleString("en-US", options);
}

// Subtitle range: "OCT – DEC", or "NOV 2025 – APR 2026" when it crosses a year
function rangeLabel(first, last) {
  const sameYear = first.slice(0, 4) === last.slice(0, 4);
  const options = sameYear ? { month: "short" } : { month: "short", year: "numeric" };
  return `${monthName(first, options)} – ${monthName(last, options)}`.toUpperCase();
}

// "INCOME" / "SPENT" written next to the last point of its line (instead of a legend)
function EndLabel({ x, y, index, lastIndex, text, color, dy }) {
  if (index !== lastIndex) return null;
  return (
    <text x={x + 10} y={y + dy} fill={color} fontSize={13} fontWeight={600}>
      {text}
    </text>
  );
}

// Hover box: income, spent, and what was saved that month
function TrendTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm shadow-lg">
      <p className={`font-semibold ${NAVY}`}>
        {monthName(point.month, { month: "long", year: "numeric" })}
        {point.soFar && " (so far)"}
      </p>
      <p className="mt-1 text-emerald-700">Income: {formatDollars(point.income)}</p>
      <p className="text-[#3563e3]">Spent: {formatDollars(point.spent)}</p>
      <p className={point.saved < 0 ? "text-red-600" : "text-slate-600"}>Saved: {formatDollars(point.saved)}</p>
    </div>
  );
}

// Income vs. spending by month, from GET /api/summary/trend (up to the last 6 months)
function TrendChart({ trend, currentMonth, failed }) {
  const header = <h2 className={`text-xl ${NAVY}`}>Monthly Trend</h2>;

  if (failed) {
    return (
      <section className={cardClass}>
        {header}
        <p className="mt-4 text-slate-500">Could not load your trends. Please try again.</p>
      </section>
    );
  }

  // A month is "active" if it has any income or spending
  const isActive = (point) => point.income > 0 || point.spent > 0;
  const activeMonths = trend.filter(isActive).length;

  if (activeMonths < MIN_ACTIVE_MONTHS) {
    return (
      <section className={cardClass}>
        {header}
        <p className="mt-4 text-slate-500">
          Trends will appear once your account has at least {MIN_ACTIVE_MONTHS} months of activity.
        </p>
      </section>
    );
  }

  // Start at the first active month, so a newer account doesn't show empty months at $0.
  // Quiet months after that stay in the chart as $0, because that's what really happened.
  const firstActive = trend.findIndex(isActive);
  const data = trend.slice(firstActive).map((point) => {
    const soFar = point.month === currentMonth; // the current month isn't over yet
    const short = monthName(point.month, { month: "short" });
    return { ...point, soFar, label: soFar ? `${short} (so far)` : short };
  });

  // If both lines end at nearly the same height, nudge the labels apart so they don't overlap
  const last = data[data.length - 1];
  const highest = Math.max(...data.flatMap((point) => [point.income, point.spent]), 1);
  const labelsClose = Math.abs(last.income - last.spent) < highest * 0.08;
  const incomeAbove = last.income >= last.spent;
  const incomeDy = labelsClose ? (incomeAbove ? -6 : 14) : 4;
  const spentDy = labelsClose ? (incomeAbove ? 14 : -6) : 4;

  return (
    <section className={cardClass}>
      {header}
      <p className="mt-1 text-xs font-medium uppercase tracking-wide text-slate-400">
        {rangeLabel(data[0].month, last.month)} · Income vs. spending ($)
      </p>
      <div className="mt-4">
        <ResponsiveContainer width="100%" height={280}>
          {/* Extra right margin leaves room for the INCOME / SPENT labels */}
          <LineChart data={data} margin={{ top: 12, right: 80, bottom: 0, left: 0 }}>
            <XAxis
              dataKey="label"
              interval={0}
              tickLine={false}
              axisLine={{ stroke: "#cbd5e1" }}
              tick={{ fontSize: 12, fill: "#64748b" }}
            />
            <YAxis
              tickFormatter={compactDollars}
              width={52}
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 11, fill: "#94a3b8" }}
            />
            <Tooltip content={<TrendTooltip />} />
            <Line
              type="linear"
              dataKey="income"
              name="Income"
              stroke={INCOME_COLOR}
              strokeWidth={2.5}
              dot={false}
              activeDot={{ r: 4 }}
              label={<EndLabel lastIndex={data.length - 1} text="INCOME" color={INCOME_COLOR} dy={incomeDy} />}
            />
            <Line
              type="linear"
              dataKey="spent"
              name="Spent"
              stroke={SPENT_COLOR}
              strokeWidth={2.5}
              dot={false}
              activeDot={{ r: 4 }}
              label={<EndLabel lastIndex={data.length - 1} text="SPENT" color={SPENT_COLOR} dy={spentDy} />}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export default TrendChart;