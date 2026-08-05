import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from streamlit_gsheets import GSheetsConnection

st.set_page_config(page_title="3P Trading Dashboard", layout="wide")

# ---------- Load data (live from Google Sheets) ----------
# Reads connection config from .streamlit/secrets.toml (local) or
# App Settings > Secrets (Streamlit Community Cloud).
conn = st.connection("gsheets", type=GSheetsConnection)

@st.cache_data(ttl=300)  # refresh every 5 minutes; lower this if you want it near-live
def load_data():
    # worksheet= must match your Google Sheet's tab name exactly (e.g. "3P Journal")
    df = conn.read(worksheet="3P Journal", header=1)
    df.columns = [c.strip() for c in df.columns]  # trims trailing spaces like "Return "
    df = df.dropna(subset=["Date"])
    df["Date"] = pd.to_datetime(df["Date"])
    return df

df = load_data()

st.sidebar.caption(f"Data refreshes every 5 min Â· last loaded {pd.Timestamp.now():%H:%M:%S}")
if st.sidebar.button("Refresh now"):
    st.cache_data.clear()
    st.rerun()

# ---------- Sidebar filters ----------
st.sidebar.header("Filters")

date_range = st.sidebar.date_input(
    "Date range",
    value=(df["Date"].min(), df["Date"].max()),
)
tickers = st.sidebar.multiselect("Ticker", sorted(df["Ticker"].dropna().unique()))
directions = st.sidebar.multiselect("Direction", sorted(df["Direction"].dropna().unique()))

filtered = df.copy()
if len(date_range) == 2:
    filtered = filtered[
        (filtered["Date"] >= pd.Timestamp(date_range[0]))
        & (filtered["Date"] <= pd.Timestamp(date_range[1]))
    ]
if tickers:
    filtered = filtered[filtered["Ticker"].isin(tickers)]
if directions:
    filtered = filtered[filtered["Direction"].isin(directions)]

# ---------- Header + KPIs ----------
st.title("3-Phase Trading Dashboard")

total_trades = len(filtered)
wins = (filtered["Gross Profit"] > 0).sum()
losses = (filtered["Gross Profit"] < 0).sum()
win_rate = wins / total_trades if total_trades else 0
total_profit = filtered["Gross Profit"].sum()
avg_win = filtered.loc[filtered["Gross Profit"] > 0, "Gross Profit"].mean()
avg_loss = filtered.loc[filtered["Gross Profit"] < 0, "Gross Profit"].mean()
expectancy = (win_rate * (avg_win or 0)) + ((1 - win_rate) * (avg_loss or 0))
gross_win_total = filtered.loc[filtered["Gross Profit"] > 0, "Gross Profit"].sum()
gross_loss_total = abs(filtered.loc[filtered["Gross Profit"] < 0, "Gross Profit"].sum())
profit_factor = gross_win_total / gross_loss_total if gross_loss_total > 0 else float("inf")

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Total Trades", total_trades)
k2.metric("Win Rate", f"{win_rate:.1%}")
k3.metric("Total Profit", f"${total_profit:,.2f}")
k4.metric("Avg Win / Loss", f"${avg_win or 0:,.1f} / ${avg_loss or 0:,.1f}")
k5.metric("Expectancy", f"${expectancy:,.2f}")
k6.metric("Profit Factor", f"{profit_factor:.2f}" if profit_factor != float("inf") else "∞")

st.divider()

# ---------- Equity curve ----------
st.subheader("Equity Curve")
equity = filtered.sort_values("Date").copy()
equity["Cumulative PnL"] = equity["Gross Profit"].cumsum()

fig_equity = go.Figure()
fig_equity.add_trace(go.Scatter(
    x=equity["Date"], y=equity["Cumulative PnL"],
    mode="lines+markers", name="Cumulative P&L ($)"
))
fig_equity.update_layout(xaxis_title="Date", yaxis_title="Cumulative P&L ($)", height=400)
st.plotly_chart(fig_equity, use_container_width=True)

import numpy as np

# ---------- Risk Metrics ----------
st.subheader("Risk Metrics")

risk_df = filtered.sort_values("Date").copy()
risk_df["Cumulative PnL"] = risk_df["Gross Profit"].cumsum()
risk_df["Running Peak"] = risk_df["Cumulative PnL"].cummax()
risk_df["Drawdown"] = risk_df["Cumulative PnL"] - risk_df["Running Peak"]

max_drawdown_dollar = risk_df["Drawdown"].min()
overall_peak = risk_df["Running Peak"].max()
max_drawdown_pct = (max_drawdown_dollar / overall_peak) if overall_peak > 0 else 0

# Historical VaR: the loss threshold not exceeded in 95% of trades
var_95 = -np.percentile(filtered["Gross Profit"], 5)
var_99 = -np.percentile(filtered["Gross Profit"], 1)

r1, r2, r3, r4 = st.columns(4)
r1.metric("Max Drawdown ($)", f"${max_drawdown_dollar:,.2f}")
r2.metric("Max Drawdown (%)", f"{max_drawdown_pct:.1%}")
r3.metric("VaR 95% (per trade)", f"${var_95:,.2f}")
r4.metric("VaR 99% (per trade)", f"${var_99:,.2f}")

# Underwater drawdown chart
fig_dd = go.Figure()
fig_dd.add_trace(go.Scatter(
    x=risk_df["Date"], y=risk_df["Drawdown"],
    mode="lines", fill="tozeroy", name="Drawdown ($)",
    line=dict(color="crimson")
))
fig_dd.update_layout(xaxis_title="Date", yaxis_title="Drawdown ($)", height=300)
st.plotly_chart(fig_dd, use_container_width=True)

import calendar

# ---------- Calendar View ----------
st.subheader("Calendar View")

daily_pnl = filtered.groupby(filtered["Date"].dt.date)["Gross Profit"].sum()

available_months = sorted(filtered["Date"].dt.to_period("M").unique())
month_labels = [m.strftime("%B %Y") for m in available_months]
selected_label = st.selectbox("Month", month_labels, index=len(month_labels) - 1 if month_labels else 0)
selected_period = available_months[month_labels.index(selected_label)]
year, month = selected_period.year, selected_period.month

cal = calendar.Calendar(firstweekday=6)  # weeks start on Sunday
month_days = cal.monthdayscalendar(year, month)
weekday_headers = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]

html = """
<style>
.cal-table {width:100%; border-collapse:collapse;}
.cal-table th {padding:6px; color:#aaa; font-size:12px;}
.cal-table td {width:14.28%; height:80px; vertical-align:top; padding:6px; border:1px solid #333; border-radius:4px;}
.cal-day {font-size:12px; color:#999;}
.cal-pnl {font-size:14px; font-weight:600; margin-top:20px;}
.cal-pos {background-color:rgba(38,166,91,0.25); color:#3fbf5f;}
.cal-neg {background-color:rgba(220,60,60,0.25); color:#e05c5c;}
.cal-empty {background-color:transparent; border:none;}
</style>
<table class="cal-table"><tr>
"""
for h in weekday_headers:
    html += f"<th>{h}</th>"
html += "</tr>"

for week in month_days:
    html += "<tr>"
    for day in week:
        if day == 0:
            html += "<td class='cal-empty'></td>"
        else:
            date_key = pd.Timestamp(year, month, day).date()
            pnl = daily_pnl.get(date_key)
            if pnl is None:
                html += f"<td><div class='cal-day'>{day}</div></td>"
            elif pnl >= 0:
                html += f"<td class='cal-pos'><div class='cal-day'>{day}</div><div class='cal-pnl'>+${pnl:,.0f}</div></td>"
            else:
                html += f"<td class='cal-neg'><div class='cal-day'>{day}</div><div class='cal-pnl'>-${abs(pnl):,.0f}</div></td>"
    html += "</tr>"
html += "</table>"

st.markdown(html, unsafe_allow_html=True)

# ---------- Breakdown charts ----------
c1, c2 = st.columns(2)

with c1:
    st.subheader("P&L by Ticker")
    by_ticker = filtered.groupby("Ticker")["Gross Profit"].sum().sort_values()
    st.plotly_chart(px.bar(by_ticker, orientation="h"), use_container_width=True)

with c2:
    st.subheader("P&L by Exit Reason")
    by_exit = filtered.groupby("Exit Reason")["Gross Profit"].sum().sort_values()
    st.plotly_chart(px.bar(by_exit, orientation="h"), use_container_width=True)

c3, c4 = st.columns(2)

with c3:
    st.subheader("Win Rate by Direction")
    wr_dir = filtered.groupby("Direction").apply(
        lambda g: (g["Gross Profit"] > 0).mean(), include_groups=False
    )
    st.plotly_chart(px.bar(wr_dir, labels={"value": "Win Rate"}), use_container_width=True)

with c4:
    st.subheader("Trades per Ticker")
    st.plotly_chart(px.pie(filtered, names="Ticker"), use_container_width=True)

# ---------- Trade log ----------
st.subheader("Trade Log")
st.dataframe(
    filtered[[
        "No.", "Date", "Ticker", "Direction", "Status", "Exit Reason",
        "Return", "Gross Profit", "Net ROI", "Account Growth"
    ]].sort_values("Date", ascending=False),
    use_container_width=True,
    hide_index=True,
)