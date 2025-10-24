# MKK Investment Tracker — v1.9.19
# - Switched to Firebase Firestore for persistent storage to prevent data loss
# - Removed local JSON file operations
# - Added Firebase initialization with improved secrets error handling
# - Fixed missing 'os' import and secrets handling
# - Fixed indentation error on imports
# - Version bumped to 1.9.19

import json
import os
import re
import sys
from datetime import datetime, date
from typing import Dict
import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import bcrypt
import firebase_admin
from firebase_admin import credentials, firestore

APP_NAME = "MKK Investment Tracker"
st.set_page_config(page_title=APP_NAME, page_icon="💠", layout="wide")

# Custom CSS for polished look and feel
st.markdown("""
    <style>
    body {
        font-family: 'Roboto', sans-serif;
    }
    .stButton>button {
        background-color: #1f77b4;
        color: white;
        border-radius: 8px;
        padding: 8px 16px;
        transition: background-color 0.3s;
    }
    .stButton>button:hover {
        background-color: #145a87;
    }
    .stDataFrame {
        border: 1px solid #e0e0e0;
        border-radius: 8px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .stTextInput>input {
        border-radius: 6px;
        padding: 6px;
        border: 1px solid #d0d0d0;
    }
    .stSelectbox select {
        border-radius: 6px;
        padding: 6px;
    }
    .metric-container {
        padding: 10px;
        margin: 5px 0;
    }
    .stTabs [role="tab"] {
        padding: 8px 16px;
        border-radius: 6px 6px 0 0;
        margin-right: 5px;
    }
    .stTabs [role="tab"][aria-selected="true"] {
        background-color: #f0f2f6;
    }
    .calculated-field {
        background-color: #f0f8ff;
    }
    </style>
""", unsafe_allow_html=True)

# Initialize Firebase
if not firebase_admin._apps:
    try:
        # Try Streamlit secrets first, fallback to environment variable
        cred_dict = st.secrets.get("FIREBASE_CREDENTIALS", os.environ.get("FIREBASE_CREDENTIALS", None))
        if cred_dict is None:
            raise ValueError("FIREBASE_CREDENTIALS not found in secrets or environment variables.")
        if isinstance(cred_dict, str):
            cred_dict = json.loads(cred_dict)
        cred = credentials.Certificate(cred_dict)
        firebase_admin.initialize_app(cred)
    except Exception as e:
        st.error(f"Firebase setup failed: {e}. Please ensure FIREBASE_CREDENTIALS is set correctly in Streamlit Cloud secrets with a valid Firebase service account JSON.")
        st.stop()
db = firestore.client()

# User and portfolio storage
def load_users():
    users = {}
    try:
        docs = db.collection("users").stream()
        for doc in docs:
            user_data = doc.to_dict()
            user_data.setdefault("portfolios", ["IRA", "ROTH IRA", "INDIVIDUAL INVESTING"])
            users[doc.id] = user_data
    except Exception as e:
        st.warning(f"Failed to load users: {e}")
    return users

def save_user(username, user_data):
    try:
        db.collection("users").document(username).set(user_data)
    except Exception as e:
        st.warning(f"Failed to save user {username}: {e}")

def get_default_data():
    return {
        "holdings": {},
        "cash_uninvested": 0.0,
        "settings": {"currency": "USD", "auto_price": True},
        "last_prices": {},
        "last_updated": None,
        "version": "1.9.19"
    }

def save_portfolio(user_id, portfolio_name, data):
    try:
        doc_id = f"{user_id}_{portfolio_name.replace(' ', '_')}"
        db.collection("portfolios").document(doc_id).set(data)
    except Exception as e:
        st.warning(f"Failed to save portfolio {portfolio_name}: {e}")

def load_portfolio(user_id, portfolio_name):
    doc_id = f"{user_id}_{portfolio_name.replace(' ', '_')}"
    try:
        doc = db.collection("portfolios").document(doc_id).get()
        if doc.exists:
            data = doc.to_dict()
            data.setdefault("holdings", {})
            data.setdefault("cash_uninvested", 0.0)
            data.setdefault("settings", {"currency": "USD", "auto_price": True})
            data.setdefault("last_prices", {})
            data.setdefault("last_updated", None)
            data["version"] = "1.9.19"
            for rec in data.get("holdings", {}).values():
                rec.setdefault("purchase_price", None)
                rec.setdefault("dividends_collected", 0.0)
                rec.setdefault("last_div_amount", 0.0)
                rec.setdefault("last_div_date", "")
                rec.setdefault("summary", "")
            return data
        else:
            default_data = get_default_data()
            save_portfolio(user_id, portfolio_name, default_data)
            return default_data
    except Exception as e:
        st.warning(f"Failed to load portfolio {portfolio_name}: {e}")
        return get_default_data()

# Login form
if "user_id" not in st.session_state or not st.session_state["user_id"]:
    st.title("Login to MKK Investment Tracker")
    st.markdown("Enter your username and password to access your portfolio, or register a new account.")
    users = load_users()
    
    with st.form(key="login_form"):
        col1, col2 = st.columns(2)
        username = col1.text_input("Username", placeholder="e.g., john123")
        password = col2.text_input("Password", type="password", placeholder="Enter your password")
        col3, col4 = st.columns(2)
        login_button = col3.form_submit_button("Login")
        register_button = col4.form_submit_button("Register")
    
    if login_button:
        if not username or not password:
            st.error("Please enter both username and password.")
        elif username in users:
            user_data = users[username]
            hashed_password = user_data["password"].encode('utf-8')
            if bcrypt.checkpw(password.encode('utf-8'), hashed_password):
                st.session_state["user_id"] = username
                if "portfolios" not in user_data or not user_data["portfolios"]:
                    user_data["portfolios"] = ["IRA", "ROTH IRA", "INDIVIDUAL INVESTING"]
                    save_user(username, user_data)
                st.session_state["current_portfolio"] = "IRA"
                st.session_state["DATA"] = load_portfolio(username, "IRA")
                st.success(f"Logged in as {username}!")
                st.rerun()
            else:
                st.error("Incorrect password.")
        else:
            st.error("Username not found. Please register.")
    
    if register_button:
        if not username or not password:
            st.error("Please enter both username and password.")
        elif username in users:
            st.error("Username already exists. Choose another or login.")
        else:
            hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
            user_data = {
                "password": hashed_password.decode('utf-8'),
                "portfolios": ["IRA", "ROTH IRA", "INDIVIDUAL INVESTING"]
            }
            save_user(username, user_data)
            for portfolio in user_data["portfolios"]:
                load_portfolio(username, portfolio)
            st.session_state["user_id"] = username
            st.session_state["current_portfolio"] = "IRA"
            st.session_state["DATA"] = load_portfolio(username, "IRA")
            st.success(f"Registered and logged in as {username}!")
            st.rerun()
else:
    users = load_users()
    user_data = users.get(st.session_state["user_id"], {})
    st.markdown(f"Logged in as: **{st.session_state['user_id']}** | Portfolio: **{st.session_state.get('current_portfolio', 'IRA')}**")
    st.info("Data is now saved to Firebase Firestore, preventing loss. Use 'Backup' tab for manual JSON exports.")

    if "DATA" not in st.session_state:
        st.session_state["DATA"] = load_portfolio(st.session_state["user_id"], st.session_state.get("current_portfolio", "IRA"))

    # Portfolio selector
    default_portfolios = ["IRA", "ROTH IRA", "INDIVIDUAL INVESTING"]
    user_portfolios = user_data.get("portfolios", [])
    portfolio_options = sorted(set(default_portfolios + user_portfolios), key=lambda x: (x not in default_portfolios, default_portfolios.index(x) if x in default_portfolios else len(default_portfolios)))
    default_index = portfolio_options.index("IRA") if "IRA" in portfolio_options else 0
    selected_portfolio = st.selectbox(
        "Select Portfolio",
        options=portfolio_options,
        index=default_index,
        key="portfolio_selector"
    )
    if selected_portfolio != st.session_state.get("current_portfolio", "IRA"):
        save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], st.session_state["DATA"])
        st.session_state["current_portfolio"] = selected_portfolio
        st.session_state["DATA"] = load_portfolio(st.session_state["user_id"], selected_portfolio)
        for key in list(st.session_state.keys()):
            if key.startswith("add_") or key.startswith("prev_add_") or key.startswith("edit_") or key.startswith("div_"):
                del st.session_state[key]
        st.rerun()

    # Utility functions
    def money_to_float(text: str) -> float:
        if text is None: return 0.0
        s = str(text).strip().replace(',', '').replace('$', '')
        try: return float(s) if s else 0.0
        except: return 0.0

    def money_str(x: float) -> str:
        if x is None or not np.isfinite(x): return ""
        return f"${x:,.2f}"

    def shares_to_float(text: str) -> float:
        if text is None: return 0.0
        s = str(text).strip().replace(',', ' ').replace('\u00a0', ' ').strip()
        s = re.sub(r'\s+', '', s)
        try: return float(s) if s else 0.0
        except: return 0.0

    def format_shares(v):
        if pd.isna(v):
            return ""
        if v == int(v):
            return f"{int(v):,}"
        else:
            s = f"{v:,.6f}"
            return s.rstrip('0').rstrip('.') if '.' in s else s

    @st.cache_data(show_spinner=False)
    def fetch_price(ticker: str) -> float:
        try:
            t = yf.Ticker(ticker)
            price = t.fast_info.get('lastPrice', float('nan'))
            if np.isnan(price):
                hist = t.history(period="5d", interval="1d")
                if hist is None or hist.empty: return float("nan")
                price = float(hist["Close"].dropna().iloc[-1])
            return price
        except Exception:
            return float("nan")

    @st.cache_data(show_spinner=False)
    def fetch_name_and_summary(ticker: str):
        try:
            tk = yf.Ticker(ticker)
            info = tk.info or {}
            name = info.get("longName") or info.get("shortName") or info.get("symbol") or ticker
            summary = info.get("longBusinessSummary") or info.get("description") or ""
            if summary: summary = (summary[:500] + "…") if len(summary) > 500 else summary
            return name, summary
        except Exception: return ticker, ""

    @st.cache_data(show_spinner=False)
    def fetch_dividend_frequency(ticker: str) -> str:
        try:
            t = yf.Ticker(ticker)
            div = t.dividends
            if div is None or len(div) < 3: return "Irregular/None"
            dates = pd.to_datetime(div.index).sort_values()
            cutoff = pd.Timestamp.utcnow() - pd.Timedelta(days=3*365)
            dates = dates[dates >= cutoff]
            if len(dates) < 3: return "Irregular/None"
            diffs = (dates[1:] - dates[:-1]).days.values
            if len(diffs) == 0: return "Irregular/None"
            med = float(np.median(diffs))
            if med <= 9: return "Weekly"
            if med <= 45: return "Monthly"
            if med <= 115: return "Quarterly"
            if med <= 220: return "Semiannual"
            if med <= 400: return "Annual"
            return "Irregular/None"
        except Exception:
            return "Irregular/None"

    st.title(f"MKK Investment Tracker - {st.session_state['current_portfolio']}")
    tab_port, tab_add, tab_edit, tab_div, tab_trueada, tab_migrate, tab_backup, tab_settings = st.tabs([
        "Portfolio", "Add Holding", "Edit Holdings", "Dividends", "True ADA", "Migration", "Backup", "Settings"
    ])

    with tab_port:
        portfolio_data = st.session_state["DATA"]
        if not portfolio_data["holdings"]:
            st.info(f"No holdings yet in {st.session_state['current_portfolio']}. Add your first position in **Add Holding**.")
        else:
            if st.button("🔄 Refresh Prices"):
                fetch_price.clear()
                updated = 0
                for tkr, rec in portfolio_data["holdings"].items():
                    p = fetch_price(tkr)
                    if np.isfinite(p):
                        portfolio_data["last_prices"][tkr] = p
                        updated += 1
                portfolio_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
                save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], portfolio_data)
                st.success(f"Refreshed {updated} tickers.")
            
            rows = []
            total_invested = 0.0
            total_value = 0.0
            total_div = 0.0
            for tkr, rec in sorted(portfolio_data["holdings"].items()):
                shares = float(rec.get("shares", 0))
                invested = float(rec.get("total_invested", 0))
                price = fetch_price(tkr) if portfolio_data["settings"].get("auto_price", True) else float('nan')
                if np.isnan(price): price = float(portfolio_data["last_prices"].get(tkr, np.nan))
                market_value = shares * price if np.isfinite(price) else 0.0
                total_invested += invested
                total_value += market_value
                total_div += float(rec.get("dividends_collected", 0.0))
                rows.append({
                    "Ticker": tkr,
                    "Name": rec.get("name", tkr),
                    "Shares": shares,
                    "Purchase Price": rec.get("purchase_price", None),
                    "Total Invested": invested,
                    "Current Price": price if np.isfinite(price) else np.nan,
                    "Total Value $": market_value if np.isfinite(market_value) else np.nan,
                    "Dividends Collected": rec.get("dividends_collected", 0.0),
                    "Dividend Frequency": fetch_dividend_frequency(tkr)
                })
            df = pd.DataFrame(rows)
            df_display = df.copy()
            for c in ["Purchase Price", "Total Invested", "Current Price", "Total Value $", "Dividends Collected"]:
                df_display[c] = df_display[c].apply(lambda v: "" if pd.isna(v) else f"${float(v):,.2f}")
            df_display["Shares"] = df_display["Shares"].apply(format_shares)
            try:
                st.dataframe(df_display.style.set_table_styles([{'selector': 'tbody tr:nth-child(odd)', 'props': 'background-color: rgba(0,0,0,0.03);'}]), use_container_width=True, height=360, hide_index=True)
            except TypeError:
                st.dataframe(df_display.style.hide(axis="index").set_table_styles([{'selector': 'tbody tr:nth-child(odd)', 'props': 'background-color: rgba(0,0,0,0.03);'}]), use_container_width=True, height=360)
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Invested", money_str(total_invested))
            c2.metric("Total Value", money_str(total_value + portfolio_data["cash_uninvested"]))
            c3.metric("Total Dividends", money_str(total_div))

    with tab_add:
        st.subheader(f"Add New Holding - {st.session_state['current_portfolio']}", divider="gray")
        portfolio_data = st.session_state["DATA"]
        with st.form(key=f"add_form_{st.session_state['current_portfolio']}"):
            ticker = st.text_input("Ticker Symbol", placeholder="e.g., AAPL", key=f"add_ticker_{st.session_state['current_portfolio']}")
            shares_text = st.text_input("Shares", placeholder="e.g., 100", key=f"add_shares_{st.session_state['current_portfolio']}")
            purchase_price_text = st.text_input("Purchase Price per Share (optional)", placeholder="$0.00", key=f"add_price_{st.session_state['current_portfolio']}")
            total_invested_text = st.text_input("Total Invested (optional, overrides shares * price)", placeholder="$0.00", key=f"add_invested_{st.session_state['current_portfolio']}")
            submitted = st.form_submit_button("Add Holding")
        if submitted:
            ticker = ticker.strip().upper()
            if ticker in portfolio_data["holdings"]:
                st.error(f"{ticker} already exists in {st.session_state['current_portfolio']}. Use 'Edit Holdings' to modify.")
            elif not ticker or not shares_text:
                st.error("Ticker and Shares are required.")
            else:
                shares = shares_to_float(shares_text)
                purchase_price = money_to_float(purchase_price_text)
                total_invested = money_to_float(total_invested_text)
                calc_invested = total_invested if total_invested > 0 else (shares * purchase_price if purchase_price > 0 else 0.0)
                if calc_invested == 0 and portfolio_data["settings"].get("auto_price", True):
                    curr_price = fetch_price(ticker)
                    if np.isfinite(curr_price):
                        calc_invested = shares * curr_price
                name, summary = fetch_name_and_summary(ticker)
                portfolio_data["holdings"][ticker] = {
                    "name": name,
                    "shares": float(shares),
                    "purchase_price": float(purchase_price) if purchase_price > 0 else None,
                    "total_invested": float(calc_invested),
                    "dividends_collected": 0.0,
                    "last_div_amount": 0.0,
                    "last_div_date": "",
                    "summary": summary
                }
                if np.isfinite(purchase_price) and purchase_price > 0:
                    portfolio_data["last_prices"][ticker] = purchase_price
                portfolio_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
                save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], portfolio_data)
                st.success(f"Added {ticker} to {st.session_state['current_portfolio']}")
                st.rerun()

    with tab_edit:
        st.subheader(f"Edit Holdings - {st.session_state['current_portfolio']}", divider="gray")
        portfolio_data = st.session_state["DATA"]
        if not portfolio_data["holdings"]:
            st.info(f"Add a holding first to {st.session_state['current_portfolio']}.")
        else:
            sel = st.selectbox("Select Ticker", options=sorted(list(portfolio_data["holdings"].keys())), key=f"edit_select_{st.session_state['current_portfolio']}")
            if sel:
                rec = portfolio_data["holdings"][sel]
                shares_val = rec.get('shares', 0)
                shares_str = format_shares(shares_val)
                with st.form(key=f"edit_form_{sel}_{st.session_state['current_portfolio']}"):
                    col1, col2 = st.columns(2)
                    shares_text = st.text_input("Shares", value=shares_str, key=f"edit_shares_text_{sel}_{st.session_state['current_portfolio']}")
                    purchase_price_text = st.text_input("Purchase Price per Share (optional)", value=money_str(rec.get("purchase_price", 0.0)), key=f"edit_price_text_{sel}_{st.session_state['current_portfolio']}", placeholder="$0.00")
                    total_invested_text = st.text_input("Total Invested (optional, overrides shares * price)", value=money_str(rec.get("total_invested", 0.0)), key=f"edit_invested_text_{sel}_{st.session_state['current_portfolio']}", placeholder="$0.00")
                    dividends_text = st.text_input("Dividends Collected", value=money_str(rec.get("dividends_collected", 0.0)), key=f"edit_divs_text_{sel}_{st.session_state['current_portfolio']}", placeholder="$0.00")
                    last_div_amt_text = st.text_input("Last Dividend Amount", value=money_str(rec.get("last_div_amount", 0.0)), key=f"edit_last_amt_text_{sel}_{st.session_state['current_portfolio']}", placeholder="$0.00")
                    last_div_date = col1.date_input("Last Dividend Date", value=date.fromisoformat(rec.get("last_div_date")) if rec.get("last_div_date") else None, key=f"edit_last_date_{sel}_{st.session_state['current_portfolio']}")
                    submitted = st.form_submit_button("💾 Save Changes")
                
                if submitted:
                    shares = shares_to_float(shares_text)
                    purchase_price = money_to_float(purchase_price_text)
                    total_invested = money_to_float(total_invested_text)
                    dividends = money_to_float(dividends_text)
                    last_div_amt = money_to_float(last_div_amt_text)
                    calc_invested = total_invested if total_invested > 0 else (shares * purchase_price if purchase_price > 0 else rec.get("total_invested", 0.0))
                    if calc_invested == 0 and portfolio_data["settings"].get("auto_price", True):
                        curr_price = fetch_price(sel)
                        if np.isfinite(curr_price):
                            calc_invested = shares * curr_price
                    _, summary = fetch_name_and_summary(sel)
                    rec = {
                        "name": rec.get("name", sel),
                        "shares": float(shares),
                        "purchase_price": float(purchase_price) if purchase_price > 0 else None,
                        "total_invested": float(calc_invested),
                        "dividends_collected": float(dividends),
                        "last_div_amount": float(last_div_amt),
                        "last_div_date": last_div_date.isoformat() if last_div_date else "",
                        "summary": summary,
                    }
                    portfolio_data["holdings"][sel] = rec
                    if np.isfinite(purchase_price) and purchase_price > 0:
                        portfolio_data["last_prices"][sel] = purchase_price
                    portfolio_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
                    save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], portfolio_data)
                    st.success(f"Updated {sel} in {st.session_state['current_portfolio']}")
                    st.rerun()

                st.markdown("---")
                st.subheader("Danger zone", divider="gray")
                st.warning(f"Delete **{sel}** permanently from {st.session_state['current_portfolio']}. This cannot be undone.", icon="⚠️")
                with st.form(key=f"delete_form_{sel}_{st.session_state['current_portfolio']}"):
                    st.write("Type the ticker to confirm deletion:")
                    confirm = st.text_input("", key=f"delete_confirm_{sel}_{st.session_state['current_portfolio']}", placeholder=sel)
                    confirm_cb = st.checkbox("I understand this action is permanent.", key=f"delete_confirm_cb_{sel}_{st.session_state['current_portfolio']}")
                    delete_submitted = st.form_submit_button(f"🗑️ Delete {sel}")
                if delete_submitted:
                    if (confirm.strip().upper() == sel.strip().upper()) and confirm_cb:
                        if sel in portfolio_data["holdings"]:
                            portfolio_data["holdings"].pop(sel, None)
                            portfolio_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
                            save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], portfolio_data)
                            st.success(f"Deleted {sel} from {st.session_state['current_portfolio']}.")
                            st.rerun()
                    else:
                        st.error("Confirmation failed. Please type the ticker exactly and check the box.")

    with tab_div:
        st.subheader(f"Quick Dividend Entry - {st.session_state['current_portfolio']}", divider="gray")
        portfolio_data = st.session_state["DATA"]
        if not portfolio_data["holdings"]:
            st.info(f"Add a holding first to {st.session_state['current_portfolio']}.")
        else:
            tickers = sorted(list(portfolio_data["holdings"].keys()))
            col1, col2, col3, col4 = st.columns([1, 1, 1, 1])
            sel = col1.selectbox("Ticker", options=tickers, key=f"div_select_{st.session_state['current_portfolio']}")
            dflt_date = date.today()
            dt = col2.date_input("Dividend date", value=dflt_date, key=f"div_date_{sel}_{st.session_state['current_portfolio']}")
            amt = col3.text_input("Dividend amount to add", value="$0.00", key=f"div_amt_{sel}_{st.session_state['current_portfolio']}")
            def _money_to_float(s):
                s = str(s).strip().replace(',', '').replace('$', '')
                try: return float(s) if s else 0.0
                except: return 0.0
            if col4.button("Add dividend"):
                add_val = _money_to_float(amt)
                portfolio_data["holdings"][sel]["dividends_collected"] = float(portfolio_data["holdings"][sel].get("dividends_collected", 0.0)) + add_val
                portfolio_data["holdings"][sel]["last_div_amount"] = add_val
                try:
                    portfolio_data["holdings"][sel]["last_div_date"] = dt.isoformat()
                except Exception:
                    portfolio_data["holdings"][sel]["last_div_date"] = str(dt)
                portfolio_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
                save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], portfolio_data)
                st.success(f"Added {money_str(add_val)} dividend to {sel} for {dt} in {st.session_state['current_portfolio']}.")
                st.rerun()

            rows = []
            total = 0.0
            for tkr, rec in sorted(portfolio_data["holdings"].items()):
                d = float(rec.get("dividends_collected", 0.0))
                last_amt = float(rec.get("last_div_amount", 0.0))
                last_dt = rec.get("last_div_date", "")
                rows.append({"Ticker": tkr,
                             "Dividends Collected": d,
                             "Last Dividend $": last_amt,
                             "Last Dividend Date": last_dt})
                total += d
            df_div = pd.DataFrame(rows).reset_index(drop=True)
            df_div["Dividends Collected"] = df_div["Dividends Collected"].apply(lambda v: f"${float(v):,.2f}")
            df_div["Last Dividend $"] = df_div["Last Dividend $"].apply(lambda v: f"${float(v):,.2f}" if v else "")
            try:
                st.dataframe(df_div.style.set_table_styles([{'selector': 'tbody tr:nth-child(odd)', 'props': 'background-color: rgba(0,0,0,0.03);'}]), use_container_width=True, height=360, hide_index=True)
            except TypeError:
                st.dataframe(df_div.style.hide(axis="index").set_table_styles([{'selector': 'tbody tr:nth-child(odd)', 'props': 'background-color: rgba(0,0,0,0.03);'}]), use_container_width=True, height=360)
            st.metric("Total Dividends Collected", money_str(total))

    with tab_trueada:
        st.subheader(f"True Adjusted Dividend Average (True ADA) - {st.session_state['current_portfolio']}", divider="gray")
        portfolio_data = st.session_state["DATA"]
        if not portfolio_data["holdings"]:
            st.info(f"Add a holding first to calculate True ADA in {st.session_state['current_portfolio']}.")
        else:
            rows = []
            sum_shares = 0.0
            sum_invested = 0.0
            sum_div = 0.0
            total_value = 0.0
            for tkr, rec in sorted(portfolio_data["holdings"].items()):
                shares = float(rec.get("shares", 0.0))
                invested = float(rec.get("total_invested", 0.0))
                divs = float(rec.get("dividends_collected", 0.0))
                true_ada = (invested - divs) / shares if shares > 0 else np.nan
                price = fetch_price(tkr) if portfolio_data["settings"].get("auto_price", True) else float('nan')
                if np.isnan(price): price = float(portfolio_data["last_prices"].get(tkr, np.nan))
                market_value = shares * price if np.isfinite(price) else np.nan
                vs_true_pct = ((price - true_ada) / true_ada * 100.0) if (shares > 0 and np.isfinite(price) and np.isfinite(true_ada) and true_ada != 0) else np.nan
                rows.append({
                    "Ticker": tkr,
                    "Shares": shares,
                    "Total Invested": invested,
                    "Dividends Collected": divs,
                    "True ADA": true_ada,
                    "Current Price": price if np.isfinite(price) else np.nan,
                    "Return vs True ADA %": vs_true_pct
                })
                sum_shares += shares
                sum_invested += invested
                sum_div += divs
                if np.isfinite(market_value): total_value += market_value

            df = pd.DataFrame(rows)
            df_display = df.copy()
            for c in ["Total Invested", "Dividends Collected", "True ADA", "Current Price"]:
                df_display[c] = df_display[c].apply(lambda v: "" if pd.isna(v) else f"${float(v):,.2f}")
            def fmt_pct(v): return "" if pd.isna(v) else f"{float(v):,.2f}%"
            df_display["Return vs True ADA %"] = df_display["Return vs True ADA %"].apply(fmt_pct)
            df_display["Shares"] = df_display["Shares"].apply(format_shares)

            def color_pct(v):
                try: x = float(str(v).replace('%', ''))
                except: return ""
                if not np.isfinite(x): return ""
                if x > 0: return "color:#16a34a;"
                if x < 0: return "color:#dc2626;"
                return ""

            styler = (df_display.style
                      .map(color_pct, subset=["Return vs True ADA %"])
                      .set_properties(subset=["Total Invested", "Dividends Collected", "True ADA", "Current Price", "Return vs True ADA %", "Shares"], **{"text-align": "right"})
                      .set_table_styles([{'selector': 'tbody tr:nth-child(odd)', 'props': 'background-color: rgba(0,0,0,0.03);'}]))

            try:
                st.dataframe(styler, use_container_width=True, height=520, hide_index=True)
            except TypeError:
                st.dataframe(styler.hide(axis="index"), use_container_width=True, height=520)

            if sum_shares > 0:
                avg_cost_portfolio = (sum_invested / sum_shares)
                true_ada_portfolio = ((sum_invested - sum_div) / sum_shares)
                improvement_pct = ((avg_cost_portfolio - true_ada_portfolio) / avg_cost_portfolio * 100.0) if avg_cost_portfolio > 0 else np.nan
            else:
                avg_cost_portfolio = np.nan
                true_ada_portfolio = np.nan
                improvement_pct = np.nan

            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Total Dividends Collected", f"${sum_div:,.2f}")
            c2.metric("Total Value", money_str(total_value + portfolio_data["cash_uninvested"]) if np.isfinite(total_value) else "—")
            c3.metric("Unadjusted Avg Cost (Portfolio)", f"${avg_cost_portfolio:,.2f}" if np.isfinite(avg_cost_portfolio) else "—")
            c4.metric("True ADA (Portfolio)", f"${true_ada_portfolio:,.2f}" if np.isfinite(true_ada_portfolio) else "—")
            c5.metric("Adjusted Basis Improvement", f"{improvement_pct:.2f}%" if np.isfinite(improvement_pct) else "—")

    with tab_migrate:
        st.subheader(f"Migrate from older version - {st.session_state['current_portfolio']}", divider="gray")
        st.caption(f"Import/merge a previous `portfolio_data.json` into {st.session_state['current_portfolio']} without losing your data.")
        upl = st.file_uploader("Choose previous JSON file", type=["json"], key=f"migrate_uploader_{st.session_state['current_portfolio']}")
        merge_mode = st.radio("Merge strategy", ["Add new tickers only", "Overwrite existing tickers with incoming data"], key=f"merge_mode_{st.session_state['current_portfolio']}")
        if upl is not None and st.button("Merge now"):
            try:
                incoming = json.load(upl)
                portfolio_data = st.session_state["DATA"]
                inc_holdings = incoming.get("holdings", incoming.get("portfolios", {}).get(st.session_state["current_portfolio"], {}).get("holdings", {}))
                added = 0
                updated = 0
                for tkr, rec in inc_holdings.items():
                    rec.setdefault("last_div_amount", 0.0)
                    rec.setdefault("last_div_date", "")
                    rec.setdefault("purchase_price", None)
                    rec.setdefault("dividends_collected", 0.0)
                    rec.setdefault("summary", "")
                    if tkr not in portfolio_data["holdings"]:
                        portfolio_data["holdings"][tkr] = rec
                        added += 1
                    else:
                        if merge_mode.startswith("Overwrite"):
                            portfolio_data["holdings"][tkr] = rec
                            updated += 1
                portfolio_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
                save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], portfolio_data)
                st.success(f"Merged successfully into {st.session_state['current_portfolio']}. Added: {added}, Updated: {updated}.")
                st.rerun()
            except Exception as e:
                st.error(f"Failed to merge: {e}")

    with tab_backup:
        st.subheader(f"Backup & Restore - {st.session_state['current_portfolio']}", divider="gray")
        portfolio_data = st.session_state["DATA"]
        new_cash_text = st.text_input("Cash Available", value=money_str(portfolio_data["cash_uninvested"]), key=f"backup_cash_text_{st.session_state['current_portfolio']}", placeholder="$0.00")
        new_cash = money_to_float(new_cash_text)
        if new_cash != portfolio_data["cash_uninvested"]:
            portfolio_data["cash_uninvested"] = new_cash
            portfolio_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
            save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], portfolio_data)
            st.rerun()
        data_json = json.dumps(st.session_state["DATA"], indent=2)
        st.download_button("⬇️ Download backup (JSON)", data=data_json, file_name=f"portfolio_{st.session_state['user_id']}_{st.session_state['current_portfolio'].replace(' ', '_')}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json", mime="application/json")
        upl = st.file_uploader("Restore from JSON backup", type=["json"], key=f"restore_uploader_{st.session_state['current_portfolio']}")
        if upl is not None and st.button("Restore now"):
            try:
                incoming = json.load(upl)
                incoming.setdefault("holdings", {})
                incoming.setdefault("cash_uninvested", 0.0)
                incoming.setdefault("settings", {"currency": "USD", "auto_price": True})
                incoming.setdefault("last_prices", {})
                incoming.setdefault("last_updated", None)
                incoming["version"] = "1.9.19"
                for rec in incoming.get("holdings", {}).values():
                    rec.setdefault("purchase_price", None)
                    rec.setdefault("dividends_collected", 0.0)
                    rec.setdefault("last_div_amount", 0.0)
                    rec.setdefault("last_div_date", "")
                    rec.setdefault("summary", "")
                st.session_state["DATA"] = incoming
                st.session_state["DATA"]["last_updated"] = datetime.now().isoformat(timespec="seconds")
                save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], st.session_state["DATA"])
                st.success(f"Backup restored to {st.session_state['current_portfolio']}.")
                st.rerun()
            except Exception as e:
                st.error(f"Failed to restore: {e}")

    with tab_settings:
        st.subheader("Settings", divider="gray")
        portfolio_data = st.session_state["DATA"]
        portfolio_data["settings"]["currency"] = st.selectbox(
            "Currency (display only)",
            ["USD", "EUR", "GBP", "JPY", "CAD"],
            index=["USD", "EUR", "GBP", "JPY", "CAD"].index(portfolio_data["settings"].get("currency", "USD")),
            key=f"currency_{st.session_state['current_portfolio']}"
        )
        portfolio_data["settings"]["auto_price"] = st.checkbox(
            "Auto-update prices from the internet",
            value=portfolio_data["settings"].get("auto_price", True),
            key=f"auto_price_{st.session_state['current_portfolio']}"
        )
        if st.button("🔄 Update all prices now"):
            fetch_price.clear()
            updated = 0
            for tkr, rec in portfolio_data["holdings"].items():
                p = fetch_price(tkr)
                if np.isfinite(p):
                    portfolio_data["last_prices"][tkr] = p
                    updated += 1
            portfolio_data["last_updated"] = datetime.now().isoformat(timespec="seconds")
            save_portfolio(st.session_state["user_id"], st.session_state["current_portfolio"], portfolio_data)
            st.success(f"Updated {updated} tickers.")
        st.markdown("---")
        st.subheader("Portfolio Management", divider="gray")
        new_portfolio_name = st.text_input("Create New Portfolio", placeholder="e.g., Taxable")
        if st.button("Create Portfolio"):
            if new_portfolio_name and new_portfolio_name not in user_data.get("portfolios", []):
                user_data["portfolios"].append(new_portfolio_name)
                save_user(st.session_state["user_id"], user_data)
                load_portfolio(st.session_state["user_id"], new_portfolio_name)
                st.success(f"Created portfolio: {new_portfolio_name}")
                st.rerun()
            elif new_portfolio_name in user_data.get("portfolios", []):
                st.error("Portfolio name already exists.")
            else:
                st.error("Enter a portfolio name.")
        st.markdown("---")
        st.subheader("Delete Portfolio", divider="gray")
        st.warning("Delete a portfolio permanently. This cannot be undone.", icon="⚠️")
        del_portfolio = st.selectbox("Select Portfolio to Delete", options=[p for p in portfolio_options if p != st.session_state["current_portfolio"]])
        if del_portfolio and st.button(f"🗑️ Delete {del_portfolio}"):
            confirm = st.text_input(f"Type '{del_portfolio}' to confirm deletion")
            if confirm == del_portfolio:
                doc_id = f"{st.session_state['user_id']}_{del_portfolio.replace(' ', '_')}"
                db.collection("portfolios").document(doc_id).delete()
                user_data["portfolios"].remove(del_portfolio)
                save_user(st.session_state["user_id"], user_data)
                st.success(f"Deleted portfolio: {del_portfolio}")
                st.rerun()
            else:
                st.error("Confirmation failed.")
        st.markdown("---")
        st.subheader("User Management", divider="gray")
        st.write(f"Current user: **{st.session_state['user_id']}**")
        if st.button("Switch User"):
            st.session_state.pop("user_id", None)
            st.session_state.pop("current_portfolio", None)
            st.session_state.pop("DATA", None)
            for key in list(st.session_state.keys()):
                if key.startswith("add_") or key.startswith("prev_add_") or key.startswith("edit_") or key.startswith("div_"):
                    del st.session_state[key]
            st.rerun()