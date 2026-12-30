import os
import time
import html
from uuid import UUID
from pathlib import Path
from datetime import date, datetime, time as datetime_time, timedelta, timezone

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# Load deployment secrets before importing backend configuration.
try:
    for key, value in st.secrets.items():
        if not isinstance(value, dict):
            os.environ.setdefault(key.upper(), str(value))
except Exception:
    pass

from sqlalchemy import select, func, or_, and_, not_
from sqlalchemy.orm import selectinload, load_only, joinedload
from googleapiclient.discovery import build

from backend.services.email_action_service import (
    approve_action,
    reject_action,
    edit_action,
)
from backend.services.gmail_sync import sync_gmail_account
from backend.services.google_account import save_google_credentials
from backend.services.google_oauth import (
    create_google_flow,
    create_oauth_state,
    read_oauth_state,
    generate_code_verifier,
)
from backend.models import EmailAccount, Email, EmailIntelligence, EmailAction
from backend.database.connection import SessionLocal
from backend.core.config import settings


st.set_page_config(
    page_title="Wingmate | Email Intelligence",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_URL = os.getenv(
    "WINGMATE_APP_URL",
    "https://wingmate.streamlit.app/"
).strip()

if not APP_URL.endswith("/"):
    APP_URL += "/"

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');

:root {
    --bg: #f8f8fc;
    --surface: #ffffff;
    --surface-soft: #f7f5ff;
    --line: #e9e7f5;
    --text: #17172b;
    --muted: #73738f;
    --purple: #6840e8;
    --purple-soft: #f0ebff;
    --green: #24a66a;
    --red: #d94b59;
    --amber: #d88927;
}

.stApp {
    background: var(--bg);
    color: var(--text);
    font-family: 'DM Sans', sans-serif;
}

[data-testid="stHeader"] {
    background: rgba(248,248,252,.92);
}

.block-container {
    max-width: 1600px;
    padding: 2rem 2.1rem 3.5rem;
}

h1, h2, h3, h4 {
    font-family: 'Manrope', sans-serif;
    color: var(--text);
    letter-spacing: -.65px;
}

h1 {
    font-size: 2rem !important;
    font-weight: 800 !important;
}

h2 {
    font-size: 1.4rem !important;
    font-weight: 750 !important;
}

h3 {
    font-size: 1.05rem !important;
    font-weight: 700 !important;
}

p, label, [data-testid="stMarkdownContainer"] {
    color: var(--text);
}

small, .muted, [data-testid="stCaptionContainer"] {
    color: var(--muted);
}

[data-testid="stSidebar"] {
    background: #ffffff;
    border-right: 1px solid var(--line);
}

[data-testid="stSidebar"] .block-container {
    padding: 1.5rem 1rem;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label {
    border-radius: 10px;
    padding: 8px 10px;
}

[data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid var(--line);
    border-radius: 15px;
    padding: 17px 19px;
    box-shadow: 0 2px 10px rgba(36, 27, 75, .025);
    min-height: 104px;
}

[data-testid="stHorizontalBlock"] [data-testid="stMetric"]:nth-child(1) {
    background: #f5f1ff;
}

[data-testid="stMetricLabel"] {
    color: #696783;
    font-weight: 600;
}

[data-testid="stMetricValue"] {
    color: #17172b;
    font-family: 'Manrope', sans-serif;
    font-weight: 800;
}

.stButton > button, .stLinkButton > a {
    border-radius: 10px;
    min-height: 42px;
    font-weight: 650;
    border: 1px solid #e5e2f1;
    background: #ffffff;
    color: #27243e;
    transition: all .15s ease;
}

.stButton > button:hover, .stLinkButton > a:hover {
    border-color: #a995f5;
    color: var(--purple);
    background: #faf9ff;
}

.stButton > button[kind="primary"] {
    background: var(--purple);
    color: #ffffff;
    border: 1px solid var(--purple);
}

.stButton > button[kind="primary"]:hover {
    background: #5730d3;
    border-color: #5730d3;
    color: #ffffff;
}

.stTextInput input, .stTextArea textarea,
.stSelectbox [data-baseweb="select"] {
    background: #ffffff;
    color: var(--text);
    border-color: #e5e2f1;
    border-radius: 10px;
}

.stTextInput input:focus, .stTextArea textarea:focus {
    border-color: #9278ed;
    box-shadow: 0 0 0 1px #9278ed;
}


.wm-brand-row {
    display: flex;
    align-items: center;
    gap: 10px;
}
.wm-mark {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 42px;
    height: 42px;
    border-radius: 13px;
    background: #eee8ff;
    flex-shrink: 0;
}
.wm-wordmark {
    color: #211a3d;
    font-family: 'Manrope', sans-serif;
    font-size: 25px;
    font-weight: 800;
    letter-spacing: -1.3px;
}
.wm-brand-tagline {
    color: #85819d;
    font-size: 11px;
    margin: 9px 0 0 2px;
}
.wm-dove-card {
    margin-top: 25px;
    padding: 15px 12px;
    border: 1px solid #ebe6fb;
    border-radius: 14px;
    background: #faf8ff;
    text-align: center;
}
.wm-dove {
    font-size: 30px;
}
.wm-dove-title {
    color: #30284b;
    font-size: 12px;
    font-weight: 700;
}
.wm-dove-subtitle {
    color: #85819d;
    font-size: 10px;
}

.wm-brand {
    font-family: 'Manrope', sans-serif;
    font-size: 23px;
    font-weight: 800;
    letter-spacing: -1px;
    color: #201b3d;
    padding: 8px 0 22px;
}

.wm-mark {
    display: inline-grid;
    place-items: center;
    width: 36px;
    height: 36px;
    border-radius: 11px;
    background: #eee8ff;
    color: var(--purple);
    margin-right: 9px;
    font-weight: 900;
}

.eyebrow {
    color: var(--purple);
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1.8px;
    text-transform: uppercase;
}

.hero, .detail-panel {
    background: #ffffff;
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 22px;
    box-shadow: 0 3px 14px rgba(36, 27, 75, .025);
}

.hero p {
    color: var(--muted);
    max-width: 650px;
    line-height: 1.7;
}

.inbox-row {
    background: #ffffff;
    border-bottom: 1px solid #ecebf2;
    padding: 5px 8px;
    min-height: 43px;
}

.inbox-row:hover {
    background: #f7f5ff;
}

.inbox-sender {
    color: #29283a;
    font-size: 13px;
    font-weight: 650;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    padding-top: 8px;
}

.inbox-subject {
    color: #29283a;
    font-size: 13px;
    font-weight: 650;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    padding-top: 2px;
}

.inbox-preview {
    color: #77758b;
    font-size: 12px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    padding-top: 8px;
}

.inbox-date {
    color: #77758b;
    font-size: 11px;
    white-space: nowrap;
    padding-top: 9px;
    text-align: right;
}

[data-testid="stHorizontalBlock"] [data-testid="stButton"] button {
    min-height: 38px !important;
}

[data-testid="stHorizontalBlock"] [data-testid="stButton"] button p {
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
}

.inbox-toolbar button {
    min-height: 34px;
}

.pill {
    display: inline-block;
    padding: 4px 9px;
    border-radius: 20px;
    background: #f0ebff;
    color: #6743d8;
    font-size: 10px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: .4px;
}

.pill-red {
    background: #fff0f0;
    color: var(--red);
}

.pill-amber {
    background: #fff6e9;
    color: var(--amber);
}

.pill-green {
    background: #eaf8f0;
    color: var(--green);
}

hr, [data-testid="stDivider"] {
    border-color: var(--line);
}

[data-testid="stExpander"] {
    background: #ffffff;
    border: 1px solid var(--line);
    border-radius: 11px;
}

[data-testid="stAlert"] {
    border-radius: 11px;
}

/* Compact Gmail-style rows, without dashboard-card buttons or tag badges. */
.st-key-inbox_rows [data-testid="stVerticalBlock"] { gap: 0 !important; }
.st-key-inbox_rows [data-testid="stHorizontalBlock"] {
    align-items: center;
    gap: 0.5rem;
    padding: 0.12rem 0.35rem;
    border-bottom: 1px solid #ecebf2;
    min-height: 46px;
}
.st-key-inbox_rows [data-testid="stHorizontalBlock"]:hover { background: #f6f5fa; }
.st-key-inbox_rows .inbox-sender {
    padding-top: 0;
    font-size: 13px;
    font-weight: 650;
}
.st-key-inbox_rows .inbox-date { padding-top: 0; font-size: 12px; }
.st-key-inbox_rows [data-testid="stButton"] { margin: 0; }
.st-key-inbox_rows [data-testid="stButton"] button {
    min-height: 34px !important;
    height: 34px !important;
    padding: 0 6px !important;
    border: 0 !important;
    border-radius: 0 !important;
    background: transparent !important;
    box-shadow: none !important;
    color: #333344 !important;
    text-align: left !important;
    justify-content: flex-start !important;
    font-size: 13px !important;
    font-weight: 450 !important;
}
.st-key-inbox_rows [data-testid="stButton"] button:hover {
    color: var(--purple) !important;
    background: transparent !important;
}
.st-key-inbox_rows [data-testid="stButton"] button p {
    overflow: hidden !important;
    white-space: nowrap !important;
    text-overflow: ellipsis !important;
    text-align: left !important;
}
.st-key-inbox_rows [data-testid="stMarkdownContainer"] { margin: 0; }

footer {
    visibility: hidden;
}

@media(max-width: 800px) {
    .block-container {
        padding: 1rem .8rem 2.5rem;
    }
}
</style>
""", unsafe_allow_html=True)


def db_session():
    return SessionLocal()


def _workspace_cache():
    cache = st.session_state.get("_wingmate_workspace_cache")
    if not isinstance(cache, dict):
        cache = {
            "emails": {},
            "priority": {},
            "details": {},
        }
        st.session_state["_wingmate_workspace_cache"] = cache
    return cache


def _workspace_cache_get(bucket, key, ttl=45):
    cache = _workspace_cache()[bucket]
    entry = cache.get(key)
    if not entry:
        return None, False

    if time.monotonic() >= entry["expires_at"]:
        cache.pop(key, None)
        return None, False

    return entry["value"], True


def _workspace_cache_set(bucket, key, value, ttl=45):
    _workspace_cache()[bucket][key] = {
        "value": value,
        "expires_at": time.monotonic() + ttl,
    }
    return value


def clear_workspace_caches(account_id=None, clear_account=False):
    cache = _workspace_cache()

    if account_id is None:
        for bucket in cache.values():
            bucket.clear()
    else:
        account_key = str(account_id)
        for bucket in cache.values():
            for key in list(bucket):
                if isinstance(key, tuple) and key[0] == account_key:
                    bucket.pop(key, None)

    if clear_account:
        st.session_state.pop("_wingmate_account_cache", None)


def get_account():
    started = time.perf_counter()

    if not getattr(st.user, "is_logged_in", False):
        return None

    identity_email = getattr(st.user, "email", None)
    if not identity_email:
        return None

    identity_key = identity_email.strip().lower()
    account_cache = st.session_state.get("_wingmate_account_cache", {})
    entry = account_cache.get(identity_key)

    if entry and time.monotonic() < entry["expires_at"]:
        print(
            f"[PERF] get_account: CACHE HIT, "
            f"total={time.perf_counter() - started:.3f}s",
            flush=True,
        )
        return entry["value"]

    with db_session() as db:
        query = (
            select(EmailAccount)
            .where(
                EmailAccount.provider == "gmail",
                func.lower(EmailAccount.email_address) == identity_key,
            )
        )
        account = db.scalars(query).first()

    if account is not None:
        account_cache[identity_key] = {
            "value": account,
            "expires_at": time.monotonic() + 45,
        }
        st.session_state["_wingmate_account_cache"] = account_cache

    print(
        f"[PERF] get_account: DB QUERY, "
        f"total={time.perf_counter() - started:.3f}s",
        flush=True,
    )
    return account


def get_inbox_filter_options(account_id):
    """Return filter labels that actually exist in this account's analyzed emails."""
    with db_session() as db:
        departments = db.scalars(
            select(EmailIntelligence.department)
            .distinct()
            .join(Email, Email.id == EmailIntelligence.email_id)
            .where(
                Email.email_account_id == account_id,
                Email.is_deleted.is_(False),
                EmailIntelligence.department.is_not(None),
                func.trim(EmailIntelligence.department) != "",
            )
            .order_by(EmailIntelligence.department)
        ).all()

        categories = db.scalars(
            select(EmailIntelligence.category)
            .distinct()
            .join(Email, Email.id == EmailIntelligence.email_id)
            .where(
                Email.email_account_id == account_id,
                Email.is_deleted.is_(False),
                EmailIntelligence.category.is_not(None),
                func.trim(EmailIntelligence.category) != "",
            )
            .order_by(EmailIntelligence.category)
        ).all()

    return (
        sorted({str(value).strip()
               for value in departments if str(value).strip()}, key=str.casefold),
        sorted({str(value).strip()
               for value in categories if str(value).strip()}, key=str.casefold),
    )


def _apply_email_filters(
    query,
    account_id,
    category=None,
    urgency=None,
    search_text="",
    department=None,
    date_from=None,
    date_to=None,
    priority_view="All",
):
    query = query.where(
        Email.email_account_id == account_id,
        Email.is_deleted.is_(False),
    )

    if department and department != "All":
        query = query.where(
            Email.intelligence.has(EmailIntelligence.department == department)
        )

    if category and category != "All":
        query = query.where(
            Email.intelligence.has(EmailIntelligence.category == category)
        )

    if urgency and urgency != "All":
        query = query.where(
            Email.intelligence.has(EmailIntelligence.urgency.ilike(urgency))
        )

    urgent_condition = or_(
        EmailIntelligence.urgency.in_(["critical", "high"]),
        EmailIntelligence.priority_score >= 80,
    )
    if priority_view == "Urgent":
        query = query.where(Email.intelligence.has(urgent_condition))
    elif priority_view == "Important":
        important_condition = and_(
            not_(urgent_condition),
            or_(
                EmailIntelligence.urgency == "medium",
                EmailIntelligence.priority_score >= 50,
            ),
        )
        query = query.where(Email.intelligence.has(important_condition))
    elif priority_view == "Normal":
        normal_condition = and_(
            not_(urgent_condition),
            EmailIntelligence.urgency != "medium",
            or_(
                EmailIntelligence.priority_score.is_(None),
                EmailIntelligence.priority_score < 50,
            ),
        )
        query = query.where(Email.intelligence.has(normal_condition))

    if date_from:
        start_at = datetime.combine(
            date_from, datetime_time.min, tzinfo=timezone.utc
        )
        query = query.where(Email.received_at >= start_at)

    if date_to:
        end_at = datetime.combine(
            date_to + timedelta(days=1),
            datetime_time.min,
            tzinfo=timezone.utc,
        )
        query = query.where(Email.received_at < end_at)

    search_key = (search_text or "").strip()
    if search_key:
        term = f"%{search_key}%"
        query = query.where(
            or_(
                Email.sender.ilike(term),
                Email.subject.ilike(term),
                Email.body_text.ilike(term),
            )
        )

    return query


def get_emails(
    account_id,
    category=None,
    urgency=None,
    search_text="",
    page=1,
    page_size=30,
    department=None,
    date_from=None,
    date_to=None,
    priority_view="All",
):
    started = time.perf_counter()
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))

    cache_key = (
        str(account_id),
        category or "All",
        urgency or "All",
        (search_text or "").strip().casefold(),
        department or "All",
        date_from.isoformat() if date_from else None,
        date_to.isoformat() if date_to else None,
        priority_view or "All",
        page,
        page_size,
    )
    cached, hit = _workspace_cache_get("emails", cache_key)
    if hit:
        print(
            f"[PERF] get_emails: CACHE HIT, page={page}, "
            f"rows={len(cached)}, total={time.perf_counter() - started:.3f}s",
            flush=True,
        )
        return cached

    query = (
        select(Email)
        .options(
            load_only(
                Email.id,
                Email.email_account_id,
                Email.sender,
                Email.subject,
                Email.body_text,
                Email.received_at,
                Email.is_deleted,
            ),
            selectinload(Email.intelligence),
        )
    )
    query = _apply_email_filters(
        query,
        account_id,
        category=category,
        urgency=urgency,
        search_text=search_text,
        department=department,
        date_from=date_from,
        date_to=date_to,
        priority_view=priority_view,
    )
    query = (
        query.order_by(Email.received_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    with db_session() as db:
        rows = list(db.scalars(query).all())

    _workspace_cache_set("emails", cache_key, rows)
    print(
        f"[PERF] get_emails: DB QUERY, page={page}, page_size={page_size}, "
        f"rows={len(rows)}, total={time.perf_counter() - started:.3f}s",
        flush=True,
    )
    return rows


def get_email_count(
    account_id,
    category=None,
    urgency=None,
    search_text="",
    department=None,
    date_from=None,
    date_to=None,
    priority_view="All",
):
    started = time.perf_counter()
    query = select(func.count(Email.id))
    query = _apply_email_filters(
        query,
        account_id,
        category=category,
        urgency=urgency,
        search_text=search_text,
        department=department,
        date_from=date_from,
        date_to=date_to,
        priority_view=priority_view,
    )

    with db_session() as db:
        total = db.scalar(query) or 0

    print(
        f"[PERF] get_email_count: total={total}, "
        f"query_time={time.perf_counter() - started:.3f}s",
        flush=True,
    )
    return total


def get_priority_emails(account_id, limit=8):
    started = time.perf_counter()
    cache_key = (str(account_id), limit)

    cached, hit = _workspace_cache_get("priority", cache_key)
    if hit:
        print(
            f"[PERF] get_priority_emails: CACHE HIT, "
            f"total={time.perf_counter() - started:.3f}s",
            flush=True,
        )
        return cached

    query = (
        select(Email)
        .outerjoin(
            EmailIntelligence,
            EmailIntelligence.email_id == Email.id,
        )
        .options(
            load_only(
                Email.id,
                Email.email_account_id,
                Email.sender,
                Email.subject,
                Email.body_text,
                Email.received_at,
                Email.is_deleted,
            ),
            selectinload(Email.intelligence),
        )
        .where(
            Email.email_account_id == account_id,
            Email.is_deleted.is_(False),
        )
        .order_by(
            EmailIntelligence.priority_score.desc().nullslast(),
            Email.received_at.desc(),
        )
        .limit(limit)
    )

    with db_session() as db:
        rows = list(db.scalars(query).all())

    _workspace_cache_set("priority", cache_key, rows)

    print(
        f"[PERF] get_priority_emails: DB QUERY, "
        f"total={time.perf_counter() - started:.3f}s, "
        f"rows={len(rows)}",
        flush=True,
    )
    return rows


def get_email_detail(account_id, email_id):
    started = time.perf_counter()

    try:
        parsed_id = UUID(str(email_id))
    except (ValueError, TypeError, AttributeError):
        return None

    cache_key = (str(account_id), str(parsed_id))
    cached, hit = _workspace_cache_get("details", cache_key)

    if hit:
        print(
            f"[PERF] get_email_detail: CACHE HIT, "
            f"total={time.perf_counter() - started:.3f}s",
            flush=True,
        )
        return cached

    query = (
        select(Email)
        .options(
            joinedload(Email.intelligence),
            selectinload(Email.action_items),
        )
        .where(
            Email.id == parsed_id,
            Email.email_account_id == account_id,
            Email.is_deleted.is_(False),
        )
    )

    with db_session() as db:
        email = db.scalars(query).first()

    if email is not None:
        _workspace_cache_set("details", cache_key, email)

    print(
        f"[PERF] get_email_detail: DB QUERY, "
        f"total={time.perf_counter() - started:.3f}s, "
        f"found={email is not None}",
        flush=True,
    )
    return email


def get_counts(account_id):
    with db_session() as db:
        total = db.scalar(
            select(func.count(Email.id)).where(
                Email.email_account_id == account_id,
                Email.is_deleted.is_(False),
            )
        ) or 0

        # AI analysis metrics are limited to the 30 newest non-deleted emails.
        eligible_email_ids = (
            select(Email.id)
            .where(
                Email.email_account_id == account_id,
                Email.is_deleted.is_(False),
            )
            .order_by(Email.received_at.desc(), Email.id.desc())
            .limit(30)
        )

        analyzed = db.scalar(
            select(func.count(EmailIntelligence.id))
            .join(Email, Email.id == EmailIntelligence.email_id)
            .where(
                Email.email_account_id == account_id,
                Email.is_deleted.is_(False),
                Email.id.in_(eligible_email_ids),
            )
        ) or 0

        pending = db.scalar(
            select(func.count(EmailAction.id))
            .join(Email, Email.id == EmailAction.email_id)
            .where(
                Email.email_account_id == account_id,
                EmailAction.approval_status == "pending",
                Email.is_deleted.is_(False),
            )
        ) or 0

        urgent = db.scalar(
            select(func.count(EmailIntelligence.id))
            .join(Email, Email.id == EmailIntelligence.email_id)
            .where(
                Email.email_account_id == account_id,
                EmailIntelligence.urgency.in_(["high", "critical"]),
                Email.is_deleted.is_(False),
                Email.id.in_(eligible_email_ids),
            )
        ) or 0

    return total, analyzed, pending, urgent


def start_google_connection():
    identity_email = getattr(st.user, "email", None)

    if not identity_email:
        st.error("Your Google identity did not provide an email address.")
        return

    code_verifier = generate_code_verifier()

    flow = create_google_flow(
        code_verifier=code_verifier,
        redirect_uri=APP_URL,
    )

    state = create_oauth_state(code_verifier)

    authorization_url, _ = flow.authorization_url(
        state=state,
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )

    st.link_button(
        "Authorize Gmail access",
        authorization_url,
        type="primary",
        use_container_width=True,
    )


def handle_google_callback():
    params = st.query_params
    code = params.get("code")
    returned_state = params.get("state")
    error = params.get("error")

    if error:
        st.query_params.clear()
        st.error("Google authorization was cancelled or could not be completed.")
        return

    if not code:
        return

    identity_email = getattr(st.user, "email", None)

    if not identity_email:
        st.error("Please sign in with Google before connecting Gmail.")
        return

    try:
        if not returned_state:
            raise ValueError("Missing OAuth state.")

        verifier = read_oauth_state(returned_state)

        flow = create_google_flow(
            state=returned_state,
            code_verifier=verifier,
            redirect_uri=APP_URL,
        )

        previous_relax_setting = os.environ.get(
            "OAUTHLIB_RELAX_TOKEN_SCOPE"
        )
        os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"

        try:
            flow.fetch_token(code=code)
        finally:
            if previous_relax_setting is None:
                os.environ.pop("OAUTHLIB_RELAX_TOKEN_SCOPE", None)
            else:
                os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = (
                    previous_relax_setting
                )

        granted_scopes = set(flow.credentials.scopes or [])
        required_scope = "https://www.googleapis.com/auth/gmail.readonly"

        if required_scope not in granted_scopes:
            raise RuntimeError(
                "Google did not grant the required Gmail read-only scope."
            )

        gmail = build(
            "gmail",
            "v1",
            credentials=flow.credentials,
            cache_discovery=False,
        )

        profile = gmail.users().getProfile(userId="me").execute()
        email_address = profile.get("emailAddress")

        if not email_address:
            raise RuntimeError("Google did not return a Gmail address.")

        if email_address.strip().lower() != identity_email.strip().lower():
            st.error(
                "The Gmail address must match the Google account "
                "you used to sign in. Please try again with the same account."
            )
            st.query_params.clear()
            return

        with db_session() as db:
            account = save_google_credentials(
                db=db,
                email_address=email_address,
                credentials=flow.credentials,
            )

            st.session_state["wingmate_account_id"] = str(account.id)
            st.session_state["wingmate_email"] = account.email_address

        st.query_params.clear()
        st.success(f"Gmail connected: {email_address}")
        st.rerun()

    except Exception as exc:
        st.error(f"Google connection failed: {type(exc).__name__}")
        st.code(str(exc))
        st.caption(
            "Temporary diagnostic. Do not share tokens, authorization codes, "
            "client secrets, or other credentials."
        )


def run_sync(account_id):
    with st.spinner("Synchronizing your Gmail inbox..."):
        try:
            with db_session() as db:
                result = sync_gmail_account(
                    db=db,
                    account_id=account_id,
                    max_messages=100,
                )
            st.success(
                f"Sync complete. {result.get('messages_processed', 0)} "
                "messages processed."
            )
        except Exception as exc:
            st.error(f"Synchronization failed: {type(exc).__name__}")


def priority_label(email):
    intelligence = email.intelligence
    if not intelligence:
        return "Not analyzed", "pill"
    score = intelligence.priority_score or 0
    if intelligence.urgency.lower() in ("critical", "high") or score >= 80:
        return "High priority", "pill pill-red"
    if intelligence.urgency.lower() == "medium" or score >= 50:
        return "Needs attention", "pill pill-amber"
    return "Normal", "pill pill-green"


def show_email_detail(email):
    intel = email.intelligence

    st.markdown('<div class="detail-panel">', unsafe_allow_html=True)
    st.markdown(f"### {email.subject or 'No subject'}")
    st.caption(f"From: {email.sender}  ·  {email.received_at}")
    st.divider()
    st.markdown("#### Message")
    st.write(email.body_text or "No readable email body.")
    st.divider()

    if not intel:
        st.info(
            "This email has not been analyzed yet. "
            "Eligible emails are processed automatically when provider capacity is available."
        )
        st.markdown("</div>", unsafe_allow_html=True)
        return

    score = intel.priority_score if intel.priority_score is not None else "N/A"
    c1, c2, c3 = st.columns(3)
    c1.metric("Priority score", score)
    c2.metric("Urgency", intel.urgency.title())
    c3.metric("Business impact", intel.business_impact.title())

    st.markdown("#### AI summary")
    st.write(intel.summary)

    st.markdown("#### Classification")
    a, b, c = st.columns(3)
    a.write(f"**Category**  \n{intel.category}")
    b.write(f"**Sender type**  \n{intel.sender_type}")
    c.write(f"**Department**  \n{intel.department}")

    st.markdown("#### Why this matters")
    st.write(intel.priority_reason)

    st.markdown("#### Key points")
    for point in intel.key_points or []:
        st.markdown(f"- {point}")

    if intel.deadlines:
        st.markdown("#### Deadlines")
        for item in intel.deadlines:
            st.write(item)

    if intel.entities:
        st.markdown("#### Mentioned in this email")

        entity_columns = st.columns(2)

        for index, item in enumerate(intel.entities):
            if isinstance(item, dict):
                entity_type = (
                    item.get("entity_type")
                    or item.get("type")
                    or item.get("label")
                    or item.get("category")
                    or "Detail"
                )
                entity_value = (
                    item.get("value")
                    or item.get("name")
                    or item.get("text")
                    or ""
                )
            else:
                entity_type = (
                    getattr(item, "entity_type", None)
                    or getattr(item, "type", None)
                    or getattr(item, "label", None)
                    or "Detail"
                )
                entity_value = (
                    getattr(item, "value", None)
                    or getattr(item, "name", None)
                    or getattr(item, "text", None)
                    or ""
                )

            if isinstance(entity_value, dict):
                entity_value = ", ".join(
                    f"{key}: {value}"
                    for key, value in entity_value.items()
                )
            elif isinstance(entity_value, list):
                entity_value = ", ".join(str(value) for value in entity_value)

            entity_label = str(entity_type).replace("_", " ").title()
            entity_value = str(entity_value).strip()

            if not entity_value:
                continue

            with entity_columns[index % 2]:
                with st.container(border=True):
                    st.caption(entity_label)
                    st.markdown(f"**{entity_value}**")
    st.markdown("#### Suggested actions")
    actions = email.action_items or []

    if not actions:
        st.caption("No action items were extracted.")
    for action in actions:
        with st.container(border=True):
            st.write(action.description)
            st.caption(
                f"Owner: {action.owner_role or 'Unassigned'} · "
                f"Deadline: {action.deadline or 'Not specified'} · "
                f"Status: {action.approval_status.title()}"
            )

            if action.approval_status == "pending":
                edited = st.text_area(
                    "Edit suggested action before review",
                    value=action.description,
                    key=f"edit_{action.id}",
                    height=90,
                )
                note = st.text_input(
                    "Review note (optional)",
                    key=f"note_{action.id}",
                )
                x, y = st.columns(2)

                if x.button("Approve action", key=f"approve_{action.id}", type="primary"):
                    try:
                        with db_session() as db:
                            if edited.strip() and edited.strip() != action.description:
                                edit_action(
                                    session=db,
                                    action_id=action.id,
                                    new_description=edited.strip(),
                                )
                            approve_action(
                                session=db,
                                action_id=action.id,
                                review_note=note or None,
                            )
                            db.commit()
                        clear_workspace_caches(email.email_account_id)
                        st.success("Action approved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(
                            f"Could not approve action: {type(exc).__name__}")

                if y.button("Reject action", key=f"reject_{action.id}"):
                    try:
                        with db_session() as db:
                            reject_action(
                                session=db,
                                action_id=action.id,
                                review_note=note or None,
                            )
                            db.commit()
                        clear_workspace_caches(email.email_account_id)
                        st.success("Action rejected.")
                        st.rerun()
                    except Exception as exc:
                        st.error(
                            f"Could not reject action: {type(exc).__name__}")

    st.markdown("</div>", unsafe_allow_html=True)


def connect_screen():
    st.markdown("""
    <div class="hero">
        <div class="eyebrow">WINGMATE IS LIVE</div>
        <h1>Your inbox deserves a second brain.</h1>
        <p>
            Wingmate is live. Sign in with Google and connect your Gmail to get
            started. Wingmate organizes business email, identifies what needs
            attention, extracts important details, and helps you review the
            next steps. Your decisions stay yours.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <style>
    div.st-key-explore_sample_email {
        border: 2px solid #8B5CF6;
        border-radius: 16px;
        padding: 12px 14px 8px 14px;
        background: rgba(139, 92, 246, 0.07);
        box-shadow: 0 0 0 4px rgba(139, 92, 246, 0.10);
        margin: 8px 0 18px 0;
    }
    div.st-key-explore_sample_email button {
        border: 1px solid #7C3AED !important;
        background: #7C3AED !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        min-height: 48px;
    }
    div.st-key-explore_sample_email button:hover {
        border-color: #6D28D9 !important;
        background: #6D28D9 !important;
        color: #FFFFFF !important;
        box-shadow: 0 4px 16px rgba(109, 40, 217, 0.24);
    }
    </style>
    """, unsafe_allow_html=True)

    with st.container():
        st.markdown(
            '<div style="color:#7C3AED;font-size:0.78rem;font-weight:800;'
            'letter-spacing:0.08em;margin-bottom:0.35rem;">'
            '✦ START HERE · NO SIGN-IN REQUIRED</div>',
            unsafe_allow_html=True,
        )
        st.markdown("### Not sure about connecting Google yet?")
        st.markdown(
            "Try Wingmate first. Explore **30 fictional business emails**, "
            "see how they are organized and analyzed, and preview action reviews. "
            "No account, password, or Gmail connection needed."
        )
        if st.button(
            "Explore Sample Email  →",
            key="explore_sample_email",
            use_container_width=True,
        ):
            st.session_state["_wingmate_demo_mode"] = True
            st.session_state.pop("_demo_selected_email_id", None)
            st.rerun()

    st.info(
        "**Google Access Notice**\n\n"
        "Wingmate is live and functional, but Google sign-in and Gmail access "
        "remain in Testing mode. Access is limited to approved test users, "
        "and Gmail authorization may need to be renewed every 7 days."
    )

    left, right = st.columns([1.15, .85], gap="large")

    with left:
        st.markdown("### One connected inbox. A clearer workday.")
        st.markdown("""
        - **Understand priority:** Find urgent and business-critical emails.
        - **See the context:** Read summaries, key points, and deadlines.
        - **Catch next steps:** Review extracted action items.
        - **Stay in control:** Approve or reject every suggested action.
        """)

        identity_email = getattr(st.user, "email", None)

        if not getattr(st.user, "is_logged_in", False):
            st.markdown("### First, sign in")
            st.write(
                "Use your Google account to securely identify your Wingmate workspace."
            )

            if st.button(
                "Continue with Google",
                type="primary",
                use_container_width=True,
            ):
                st.login()
        else:
            st.markdown("### Step 2 ? Connect Gmail")
            st.success(f"Signed in as {identity_email}")
            st.write(
                "Authorize read-only Gmail access to connect your inbox. "
                "Use the same Google account you signed in with."
            )
            start_google_connection()

    with right:
        st.markdown("""
        <div class="detail-panel">
            <div class="eyebrow">HOW WINGMATE WORKS</div>
            <h3>01 ? Sign in</h3>
            <p class="muted">Google securely identifies your account.</p>
            <hr>
            <h3>02 ? Connect Gmail</h3>
            <p class="muted">Authorize Wingmate to read your Gmail messages.</p>
            <hr>
            <h3>03 ? Understand</h3>
            <p class="muted">Emails are synchronized, classified, and enriched with useful intelligence.</p>
            <hr>
            <h3>04 ? Take control</h3>
            <p class="muted">Review suggested actions and decide what happens next.</p>
        </div>
        """, unsafe_allow_html=True)



# This workspace is entirely static demonstration data. It never queries or
# writes to the production database, connects Gmail, or invokes AI providers.
_SAMPLE_EMAIL_ROWS = [
    ("billing@northstar.example", "Invoice 2048 is overdue", "Finance", "Finance", "critical", 96, 1,
     "Hello, our records show invoice 2048 is still outstanding. Could you confirm the payment status today? The balance is $4,850 and the original due date was Monday.",
     "A client is requesting an update on an overdue $4,850 invoice. Payment status needs prompt confirmation.",
     "Confirm the payment status for invoice 2048.", "Finance team", "Today", "pending", ""),
    ("olivia@cedarworks.example", "Revised proposal for the spring launch", "Clients", "Sales", "high", 84, 1,
     "Thanks for the discussion yesterday. We have attached the revised proposal and would appreciate your feedback on the updated scope and launch dates by Thursday.",
     "A client has sent a revised project proposal and is waiting for feedback on scope and timing.",
     "Review the revised proposal and send consolidated feedback.", "Account manager", "Thursday", "pending", ""),
    ("recruiting@atlaslabs.example", "Interview availability for Maya Chen", "Candidates", "People", "medium", 62, 2,
     "Maya is available Tuesday at 10:00 or Wednesday at 14:00 for the next interview. Please let us know which slot works for the panel.",
     "A candidate has provided two interview slots for the next stage.",
     "Confirm one interview slot with the panel.", "Recruiting", "Tomorrow", "approved", "Approved in this sample review. The panel's availability was confirmed."),
    ("james@harborview.example", "Quarterly account review", "Meetings", "Operations", "medium", 58, 2,
     "Could we schedule our quarterly account review next week? Suggested topics are delivery progress, open risks, and next-quarter priorities.",
     "A business contact is requesting a quarterly review meeting with three proposed agenda topics.",
     "Coordinate a time for the quarterly account review.", "Operations", "Next week", "approved", "Approved as a coordination task in this fictional example."),
    ("news@brightdesk.example", "This month's product updates", "Promotions", "Marketing", "low", 18, 2,
     "Our monthly product digest is here, featuring workflow tips, feature announcements, and customer stories.",
     "A routine product newsletter. No direct business action is required.",
     "", "", "", "", ""),
    ("talent@atlaslabs.example", "Approval needed: Data analyst role", "Candidates", "People", "high", 82, 3,
     "The hiring manager has completed the role brief for the data analyst position. Please confirm the approved headcount and salary band before the role is published.",
     "A new role is ready to publish, but headcount and salary-band confirmation are still required.",
     "Confirm approved headcount and salary band.", "Hiring manager", "Friday", "pending", ""),
    ("support@cedarworks.example", "Escalation: delivery issue on order 771", "Clients", "Support", "high", 87, 3,
     "Our order has not arrived and the tracking page has not changed for four days. This is affecting our planned customer rollout. Please investigate and share an updated delivery estimate.",
     "A customer reports a delayed order that is affecting a rollout and requests an investigation.",
     "Investigate order 771 and send the customer an updated delivery estimate.", "Customer support", "Today", "rejected", "Rejected in this sample review because the suggested owner was incorrect. Reassign before taking action."),
    ("payroll@northstar.example", "Payroll discrepancy: March adjustment", "Finance", "Finance", "critical", 94, 3,
     "The March payroll export appears to contain a duplicate adjustment for one employee. Please verify the source record before the payroll file is finalized.",
     "A possible duplicate payroll adjustment needs verification before payroll is finalized.",
     "Verify the duplicate adjustment against the source payroll record.", "Payroll", "Before payroll finalization", "pending", ""),
    ("contracts@stonebridge.example", "Contract renewal draft for review", "Finance", "Legal", "high", 79, 4,
     "The supplier renewal draft is ready. The updated annual fee and revised termination clause are highlighted for review before signature.",
     "A supplier renewal draft contains changes to the annual fee and termination clause.",
     "Review the updated fee and termination clause.", "Legal", "Wednesday", "approved", "Approved for legal review only. No contract was signed."),
    ("events@brightdesk.example", "You're invited: Operations webinar", "Promotions", "Marketing", "low", 12, 4,
     "Join our free webinar for practical ideas on improving team workflows and reducing repetitive admin.",
     "A general webinar invitation with no time-sensitive business request.",
     "", "", "", "", ""),
    ("office@harborview.example", "Board pack: final numbers needed", "Important", "Leadership", "high", 86, 5,
     "The board pack is being assembled. Please provide the final operating figures and a short explanation of any material changes before the pack is circulated.",
     "Final operating figures and explanations are needed for an upcoming board pack.",
     "Provide final operating figures and explanations for material changes.", "Finance lead", "Tomorrow", "pending", ""),
    ("careers@atlaslabs.example", "Application received: Jordan Lee", "Candidates", "People", "normal", 38, 5,
     "Jordan has applied for the product analyst role. The application and portfolio are attached for the recruiting team's review.",
     "A new candidate application has arrived for the product analyst role.",
     "Review Jordan's application and portfolio.", "Recruiting", "This week", "approved", "Approved for initial screening in this sample."),
    ("onboarding@cedarworks.example", "New team onboarding checklist", "Clients", "Customer Success", "medium", 57, 6,
     "Our new team members start next week. Could you share the onboarding checklist and confirm who will lead the first walkthrough?",
     "A client requests onboarding materials and a named contact for the first walkthrough.",
     "Share the onboarding checklist and confirm the walkthrough lead.", "Customer success", "Monday", "pending", ""),
    ("accounts@northstar.example", "Second notice: invoice 1982", "Finance", "Finance", "critical", 98, 6,
     "This is a second notice that invoice 1982 remains unpaid. Please confirm whether payment has been scheduled or let us know if there is a dispute.",
     "A supplier has sent a second overdue-invoice notice and requests payment or dispute confirmation.",
     "Check invoice 1982 and respond with payment or dispute status.", "Accounts payable", "Today", "rejected", "Rejected in this sample review because the invoice was already disputed. Verify the account record first."),
    ("lena@harborview.example", "Product launch planning session", "Meetings", "Product", "medium", 55, 7,
     "Let's meet to align on launch readiness, support coverage, and the customer announcement plan. Please bring any open dependencies.",
     "A planning meeting is proposed to align launch readiness and customer communications.",
     "Prepare open dependencies for the launch planning session.", "Product team", "Next week", "approved", "Approved as a preparation task in this example."),
    ("digest@brightdesk.example", "Weekly industry reading list", "Promotions", "Marketing", "low", 10, 7,
     "Here are this week's articles and reports selected for operations and technology teams.",
     "A routine industry digest. No direct action is requested.",
     "", "", "", "", ""),
    ("priority@cedarworks.example", "Service escalation: access unavailable", "Clients", "Support", "high", 89, 8,
     "Our team has been unable to access the workspace since this morning. Several time-sensitive tasks are blocked. Please confirm that the incident is being investigated.",
     "A customer reports a service access issue that is blocking time-sensitive work.",
     "Investigate the access incident and provide a customer update.", "Technical support", "Today", "pending", ""),
    ("expenses@northstar.example", "Receipt submitted: team travel", "Finance", "Finance", "normal", 34, 8,
     "Attached is the receipt for the approved team travel expense. Please let me know if any additional documentation is required.",
     "A team member submitted a travel receipt for expense processing.",
     "Check the receipt and process the expense claim.", "Finance operations", "This week", "approved", "Approved for routine expense processing in this fictional example."),
    ("recruiting@atlaslabs.example", "Interview feedback requested: Sam Rivera", "Candidates", "People", "medium", 60, 9,
     "The interview with Sam is complete. Please add your feedback to the hiring scorecard so the team can decide on next steps.",
     "Interview feedback is outstanding for a completed candidate interview.",
     "Submit interview feedback in the hiring scorecard.", "Interview panel", "Tomorrow", "pending", ""),
    ("project@stonebridge.example", "Kickoff agenda and project owners", "Meetings", "Operations", "high", 81, 9,
     "The kickoff is confirmed. The agenda covers milestones, dependencies, and ownership. Please review the owner list before the meeting.",
     "A project kickoff is confirmed and asks attendees to review milestones and ownership.",
     "Review the project owner list before the kickoff.", "Project lead", "Before kickoff", "approved", "Approved in this example. This is a review decision, not an executed project change."),
    ("offers@brightdesk.example", "Renewal offer available this month", "Promotions", "Marketing", "low", 22, 10,
     "Your annual plan renewal offer is available through the end of the month. View the details in your account portal.",
     "A promotional renewal message with no immediate operational request.",
     "", "", "", "", ""),
    ("receipts@northstar.example", "Payment received for invoice 2011", "Finance", "Finance", "normal", 42, 11,
     "This confirms receipt of payment for invoice 2011. Thank you for your prompt attention.",
     "A supplier confirms payment receipt for invoice 2011.",
     "Match the payment confirmation to invoice 2011.", "Accounts receivable", "This week", "approved", "Approved for routine reconciliation in this sample."),
    ("maria@cedarworks.example", "Change request: additional reporting scope", "Clients", "Sales", "high", 83, 12,
     "We would like to add a monthly reporting view to the agreed scope. Please let us know the impact on delivery timing and cost before we proceed.",
     "A client requests additional reporting scope and wants an estimate of cost and schedule impact.",
     "Assess the scope change and provide a cost and timeline estimate.", "Account manager", "Thursday", "pending", ""),
    ("careers@atlaslabs.example", "Interview reschedule request", "Candidates", "People", "normal", 32, 13,
     "I am sorry, but I need to reschedule our interview due to a calendar conflict. Could we look at another time later this week?",
     "A candidate requests a new interview time due to a scheduling conflict.",
     "Offer alternative interview times.", "Recruiting", "This week", "rejected", "Rejected as a duplicate action because a replacement interview was already scheduled."),
    ("minutes@harborview.example", "Notes and decisions from Monday's review", "Meetings", "Operations", "medium", 54, 14,
     "Attached are the notes from Monday's review. The team agreed to track the open risks and revisit the delivery forecast at the next check-in.",
     "Meeting notes record open risks and a follow-up on the delivery forecast.",
     "Carry the open risks into the next check-in agenda.", "Project lead", "Next check-in", "approved", "Approved as a follow-up reminder in this sample."),
    ("deals@brightdesk.example", "A little something for your next order", "Promotions", "Marketing", "low", 8, 15,
     "Use the seasonal offer code at checkout before it expires. Terms and conditions apply.",
     "A general discount promotion. No business action is required.",
     "", "", "", "", ""),
    ("tax@northstar.example", "Year-end tax documents required", "Finance", "Finance", "high", 80, 16,
     "Please provide the missing year-end tax documents so the filing package can be completed. Let us know if any document is unavailable.",
     "The finance provider is waiting for missing year-end tax documents.",
     "Gather and send the missing year-end tax documents.", "Finance", "Friday", "pending", ""),
    ("feedback@cedarworks.example", "Customer feedback after rollout", "Clients", "Customer Success", "normal", 40, 17,
     "The rollout went smoothly and our team appreciated the clear handover. We have one small suggestion about the reporting layout for future releases.",
     "A customer shares positive rollout feedback and one suggestion for a future improvement.",
     "Record the reporting-layout suggestion for product review.", "Customer success", "Next planning cycle", "approved", "Approved for backlog consideration in this example."),
    ("leadership@harborview.example", "Leadership sync: risks and priorities", "Meetings", "Leadership", "medium", 59, 18,
     "For our next leadership sync, please bring the current risk register and the top priorities for the coming fortnight.",
     "A leadership meeting requests an updated risk register and near-term priorities.",
     "Prepare the current risk register and fortnight priorities.", "Department leads", "Before the meeting", "pending", ""),
    ("recruiting@atlaslabs.example", "Recruitment pipeline update", "Candidates", "People", "normal", 36, 19,
     "Here is the weekly recruitment pipeline update, including applications received, interviews completed, and roles still open.",
     "A routine recruitment pipeline update with no individual decision request.",
     "Review open roles during the weekly recruiting check-in.", "Recruiting lead", "Weekly check-in", "approved", "Approved as a recurring review reminder in this sample."),
]

def _sample_emails():
    now = datetime.now(timezone.utc)
    emails = []
    for index, row in enumerate(_SAMPLE_EMAIL_ROWS, start=1):
        (sender, subject, category, department, urgency, score, days_ago,
         body, summary, action_text, owner, deadline, status, review_note) = row
        action_items = []
        if action_text:
            action_items.append({
                "description": action_text,
                "owner": owner,
                "deadline": deadline,
                "status": status,
                "review_note": review_note,
            })
        emails.append({
            "id": f"sample-{index:02d}",
            "sender": sender,
            "subject": subject,
            "category": category,
            "department": department,
            "urgency": urgency,
            "score": score,
            "received_at": now - timedelta(days=days_ago),
            "body": body,
            "summary": summary,
            "key_points": [
                summary,
                f"Classification: {category} / {department}.",
                "This is preloaded fictional analysis for demonstration purposes.",
            ],
            "priority_reason": (
                f"Classified as {urgency} priority based on the business context "
                "described in this fictional message."
            ),
            "deadlines": [deadline] if deadline else [],
            "entities": [
                {"label": "Sender organization", "value": sender.split("@")[-1].replace(".example", "").replace(".", " ").title()},
            ],
            "actions": action_items,
        })
    return emails


def _demo_status_label(status):
    return {
        "pending": "Pending review (sample)",
        "approved": "Approved (sample)",
        "rejected": "Rejected (sample)",
    }.get(status, "No action")


def _render_demo_email_detail(email):
    st.markdown('<div class="detail-panel">', unsafe_allow_html=True)
    st.markdown(f"### {html.escape(email['subject'])}")
    st.caption(
        f"From: {html.escape(email['sender'])} · "
        f"{email['received_at'].strftime('%b %d, %Y')}"
    )
    st.divider()
    st.markdown("#### Message")
    st.write(email["body"])
    st.divider()
    st.markdown("#### AI analysis · Sample")
    first, second, third = st.columns(3)
    first.metric("Priority score", email["score"])
    second.metric("Urgency", email["urgency"].title())
    third.metric("Business impact", "High" if email["score"] >= 80 else "Moderate" if email["score"] >= 50 else "Low")
    st.markdown("#### Summary")
    st.write(email["summary"])
    st.markdown("#### Classification")
    a, b, c = st.columns(3)
    a.write(f"**Category**  \n{email['category']}")
    b.write(f"**Department**  \n{email['department']}")
    c.write("**Sender type**  \nBusiness contact")
    st.markdown("#### Why this matters")
    st.write(email["priority_reason"])
    st.markdown("#### Key points")
    for point in email["key_points"]:
        st.markdown(f"- {point}")
    if email["deadlines"]:
        st.markdown("#### Deadlines")
        for deadline in email["deadlines"]:
            st.write(deadline)
    st.markdown("#### Mentioned in this email")
    for entity in email["entities"]:
        with st.container(border=True):
            st.caption(entity["label"])
            st.write(entity["value"])
    st.markdown("#### Suggested actions · Simulation only")
    if not email["actions"]:
        st.caption("No action suggested for this sample email.")
    for action in email["actions"]:
        with st.container(border=True):
            st.write(action["description"])
            st.caption(
                f"Owner: {action['owner']} · Deadline: {action['deadline']} · "
                f"Status: {_demo_status_label(action['status'])}"
            )
            if action["review_note"]:
                st.info(f"Sample review note: {action['review_note']}")
    st.caption("Fictional email and preloaded sample analysis. No real action can be taken here.")
    st.markdown("</div>", unsafe_allow_html=True)


def demo_workspace():
    emails = _sample_emails()
    categories = ["Finance", "Clients", "Meetings", "Promotions", "Candidates", "Important"]
    actions = [
        (email, action)
        for email in emails
        for action in email["actions"]
    ]
    st.warning(
        "**DEMO ONLY · SAMPLE DATA**  \n"
        "This workspace contains 30 fictional emails and preloaded example analysis. "
        "Senders, messages, priorities, and review decisions are illustrative only. "
        "Nothing is connected to Gmail, saved to a real account, or executed."
    )

    if st.session_state.pop("_demo_navigate_to_inbox", False):
        st.session_state["demo_navigation"] = "Inbox"

    with st.sidebar:
        st.markdown(
            '<div class="wm-brand"><span class="wm-mark">W</span>Sample Email</div>',
            unsafe_allow_html=True,
        )
        st.markdown('<span class="pill">DEMO DATA</span>', unsafe_allow_html=True)
        st.caption("30 fictional emails · Read-only workspace")
        st.divider()
        page = st.radio(
            "Sample workspace",
            ["Overview", "Inbox", "Action review"],
            key="demo_navigation",
            label_visibility="collapsed",
        )
        st.divider()
        st.caption("No Gmail account connected")
        if st.button("Exit demo", key="exit_sample_email", use_container_width=True):
            st.session_state["_wingmate_demo_mode"] = False
            st.session_state.pop("_demo_selected_email_id", None)
            st.rerun()

    if page == "Overview":
        st.markdown('<div class="eyebrow">SAMPLE WORKSPACE</div><h1>Sample Email</h1>', unsafe_allow_html=True)
        st.caption("A preview of how Wingmate organizes and analyzes a business inbox.")
        metrics = st.columns(4)
        metrics[0].metric("Sample emails", len(emails))
        metrics[1].metric("Categories", len(categories))
        metrics[2].metric("Sample actions", len(actions))
        metrics[3].metric("High priority", sum(1 for item in emails if item["score"] >= 80))
        st.markdown("### Example inbox activity")
        category_cols = st.columns(3)
        for index, category in enumerate(categories):
            count = sum(1 for item in emails if item["category"] == category)
            category_cols[index % 3].metric(category, count)
        st.markdown("### Recent sample emails")
        for email in emails[:6]:
            left, middle, right = st.columns([1.2, 4.8, 1])
            left.caption(email["sender"].split("@")[0])
            middle.write(f"**{email['subject']}**")
            right.caption(email["urgency"].title())
            if st.button("Open sample", key=f"demo_overview_open_{email['id']}"):
                st.session_state["_demo_selected_email_id"] = email["id"]
                st.session_state["_demo_navigate_to_inbox"] = True
                st.rerun()
        st.caption("All figures and decisions in this overview are fictional sample data.")

    elif page == "Inbox":
        st.markdown('<div class="eyebrow">DEMO INBOX</div><h1>Sample Email</h1>', unsafe_allow_html=True)
        st.caption("30 fictional emails with preloaded example classifications and analysis.")
        search_col, category_col, urgency_col = st.columns([2, 1, 1])
        search = search_col.text_input("Search sample emails", key="demo_search")
        category_filter = category_col.selectbox("Category", ["All"] + categories, key="demo_category")
        urgency_filter = urgency_col.selectbox("Urgency", ["All", "critical", "high", "medium", "normal", "low"], key="demo_urgency")
        filtered = [
            email for email in emails
            if (category_filter == "All" or email["category"] == category_filter)
            and (urgency_filter == "All" or email["urgency"] == urgency_filter)
            and (not search or search.casefold() in " ".join([
                email["sender"], email["subject"], email["body"], email["summary"]
            ]).casefold())
        ]
        selected_id = st.session_state.get("_demo_selected_email_id")
        selected = next((item for item in emails if item["id"] == selected_id), None)
        if selected:
            if st.button("← Back to sample inbox", key="demo_back_to_inbox"):
                st.session_state.pop("_demo_selected_email_id", None)
                st.rerun()
            _render_demo_email_detail(selected)
        else:
            st.caption(f"{len(filtered)} sample emails")
            for email in filtered:
                left, middle, right = st.columns([1.35, 5, 1.1])
                left.caption(email["sender"].split("@")[0])
                middle.write(f"**{email['subject']}**")
                middle.caption(f"{email['category']} · {email['department']} · Sample analysis available")
                right.caption(email["urgency"].title())
                if st.button("Open", key=f"demo_open_{email['id']}", use_container_width=True):
                    st.session_state["_demo_selected_email_id"] = email["id"]
                    st.rerun()
            if not filtered:
                st.info("No sample emails match these filters.")

    elif page == "Action review":
        st.markdown('<div class="eyebrow">SAMPLE HUMAN REVIEW</div><h1>Action review</h1>', unsafe_allow_html=True)
        st.caption("These are illustrative review outcomes. The controls are intentionally read-only.")
        status_filter = st.segmented_control(
            "Sample review status",
            ["All", "pending", "approved", "rejected"],
            default="All",
            key="demo_action_status",
        )
        filtered_actions = [
            (email, action) for email, action in actions
            if status_filter == "All" or action["status"] == status_filter
        ]
        counts = st.columns(3)
        for column, status in zip(counts, ["pending", "approved", "rejected"]):
            count = sum(1 for _, action in actions if action["status"] == status)
            column.metric(_demo_status_label(status), count)
        st.caption(f"{len(filtered_actions)} sample action items")
        for email, action in filtered_actions:
            with st.container(border=True):
                st.markdown(f"**{action['description']}**")
                st.caption(f"Sample email: {email['subject']} · From: {email['sender']}")
                a, b, c = st.columns(3)
                a.write(f"**Owner**  \n{action['owner']}")
                b.write(f"**Deadline**  \n{action['deadline']}")
                c.write(f"**Status**  \n{_demo_status_label(action['status'])}")
                if action["review_note"]:
                    st.info(f"Sample review note: {action['review_note']}")
        st.caption("No approve, reject, edit, sync, or send operation is available in the demo.")



def dashboard(account):
    account_id = account.id
    total, analyzed, pending, urgent = get_counts(account_id)
    awaiting = max(0, min(total, 30) - analyzed)

    st.markdown(
        '<div class="eyebrow">YOUR WORKSPACE</div>'
        '<h1>Overview</h1>'
        '<p style="color:#73738f">Your inbox, in good hands.</p>',
        unsafe_allow_html=True,
    )

    st.info(
        "**About AI email analysis**\n\n"
        "Wingmate analyzes up to the 30 newest emails in each connected account. "
        "All imported emails remain available in your inbox, and you can still "
        "open and read older emails. Emails outside that 30-email window are "
        "not analyzed by AI.\n\n"
        "The 30-email window is a product processing limit. Separately, Groq's "
        "rate limits can temporarily delay analysis of eligible emails. "
        "Wingmate resumes queued processing when provider capacity is available."
    )

    metric_cols = st.columns(4)
    metric_cols[0].metric("Emails to review", awaiting)
    metric_cols[1].metric("High priority", urgent)
    metric_cols[2].metric("Analyzed", analyzed)
    metric_cols[3].metric("Actions pending", pending)

    sync_col, analyze_col, account_col = st.columns([1, 1, 2])
    with sync_col:
        if st.button("Synchronize Gmail", type="primary", use_container_width=True, key="overview_sync"):
            run_sync(account_id)
            clear_workspace_caches(account_id, clear_account=True)
            st.rerun()
    with analyze_col:
        st.button(
            "AI analysis runs automatically",
            disabled=True,
            use_container_width=True,
            key="overview_analysis_status",
        )
    with account_col:
        st.caption(
            f"Connected account: {account.email_address} "
            f"· {account.connection_status.title()}"
        )

    st.divider()
    st.markdown("### Recent emails")
    st.caption("Select an email to open its full reading view.")
    emails = get_priority_emails(account_id, limit=8)
    if not emails:
        st.info("Your inbox is empty. Synchronize Gmail to get started.")
        return

    for email in emails:
        label, css = priority_label(email)
        sender = html.escape(email.sender or "Unknown sender")
        subject = html.escape(email.subject or "No subject")
        preview_text = " ".join((email.body_text or "").split())
        preview = html.escape(
            preview_text[:110] + ("…" if len(preview_text) > 110 else ""))
        received = email.received_at.strftime(
            "%b %d") if email.received_at else ""
        sender_col, subject_col, date_col, priority_col, open_col = st.columns(
            [1.35, 4.4, 0.65, 0.85, 0.8], gap="small"
        )
        with sender_col:
            st.markdown(
                f'<div class="inbox-sender">{sender}</div>', unsafe_allow_html=True)
        with subject_col:
            st.markdown(
                f'<div class="inbox-subject">{subject}</div>'
                f'<div class="inbox-preview">{preview}</div>',
                unsafe_allow_html=True,
            )
        with date_col:
            st.caption(received)
        with priority_col:
            st.markdown(
                f'<div style="padding-top:7px"><span class="{css}">{label}</span></div>', unsafe_allow_html=True)
        with open_col:
            if st.button("Open", key=f"overview_open_{email.id}", use_container_width=True):
                st.session_state["_pending_open_email_id"] = str(email.id)
                st.session_state["pending_navigation"] = "Inbox"
                st.rerun()

    if st.button("View all emails", key="overview_view_all"):
        st.session_state["pending_navigation"] = "Inbox"
        st.rerun()


def inbox_page(account):
    st.markdown(
        '<div class="eyebrow">EMAIL MANAGEMENT</div><h1>Your inbox</h1>',
        unsafe_allow_html=True,
    )
    departments, categories = get_inbox_filter_options(account.id)

    top = st.columns([1.65, 1.2, 1.1, 1.0, 0.8])
    search_text = top[0].text_input(
        "Search emails",
        placeholder="Sender, subject, or content",
        key="inbox_search",
    )
    department_options = ["All"] + departments
    department = top[1].selectbox(
        "Department", department_options, key="inbox_department",
    )
    priority_view = top[2].selectbox(
        "Priority", ["All", "Urgent", "Important", "Normal"],
        key="inbox_priority",
    )
    date_filter = top[3].selectbox(
        "Date",
        [
            "All time", "Last 3 days", "Last 7 days", "Last 30 days",
            "This month", "Older than one month", "Custom range",
        ],
        key="inbox_date_filter",
    )
    if top[4].button("Sync now", type="primary", use_container_width=True):
        run_sync(account.id)
        clear_workspace_caches(account.id, clear_account=True)
        st.rerun()

    today = datetime.now(timezone.utc).date()
    date_from = None
    date_to = None
    if date_filter == "Last 3 days":
        date_from, date_to = today - timedelta(days=2), today
    elif date_filter == "Last 7 days":
        date_from, date_to = today - timedelta(days=6), today
    elif date_filter == "Last 30 days":
        date_from, date_to = today - timedelta(days=29), today
    elif date_filter == "This month":
        date_from, date_to = today.replace(day=1), today
    elif date_filter == "Older than one month":
        date_to = today - timedelta(days=31)
    elif date_filter == "Custom range":
        custom_cols = st.columns(2)
        date_from = custom_cols[0].date_input(
            "From", value=today - timedelta(days=7), key="inbox_custom_from",
        )
        date_to = custom_cols[1].date_input(
            "To", value=today, key="inbox_custom_to",
        )
        if date_from > date_to:
            st.warning("The start date must be on or before the end date.")
            return

    with st.expander("More filters"):
        extra_cols = st.columns(2)
        category = extra_cols[0].selectbox(
            "Category", ["All"] + categories, key="inbox_category",
        )
        urgency = extra_cols[1].selectbox(
            "Exact urgency", ["All", "critical", "high", "medium", "low"],
            key="inbox_urgency",
        )

    filter_signature = (
        (search_text or "").strip().casefold(), department, priority_view,
        date_filter, date_from.isoformat() if date_from else None,
        date_to.isoformat() if date_to else None, category, urgency,
    )
    if st.session_state.get("_wingmate_inbox_filter_signature") != filter_signature:
        st.session_state["_wingmate_inbox_filter_signature"] = filter_signature
        st.session_state["_wingmate_inbox_page"] = 1
        st.session_state.pop("selected_email_id", None)

    pending_open_email_id = st.session_state.pop(
        "_pending_open_email_id", None)
    if pending_open_email_id:
        st.session_state["selected_email_id"] = pending_open_email_id

    page_size = 30
    page_number = st.session_state.get("_wingmate_inbox_page", 1)
    total_emails = get_email_count(
        account.id, category=category, urgency=urgency,
        search_text=search_text, department=department,
        date_from=date_from, date_to=date_to, priority_view=priority_view,
    )
    total_pages = max(1, (total_emails + page_size - 1) // page_size)
    if page_number > total_pages:
        page_number = total_pages
        st.session_state["_wingmate_inbox_page"] = page_number

    emails = get_emails(
        account.id, category=category, urgency=urgency,
        search_text=search_text, page=page_number, page_size=page_size,
        department=department, date_from=date_from, date_to=date_to,
        priority_view=priority_view,
    )

    # Selecting an email switches to a dedicated reading view. The list is
    # hidden until Back is pressed, keeping the reading area uncluttered.
    selected_id = st.session_state.get("selected_email_id")
    if selected_id:
        selected = get_email_detail(account.id, selected_id)
        if selected is None:
            st.session_state.pop("selected_email_id", None)
            st.rerun()

        toolbar_left, toolbar_right = st.columns([1, 5])
        if toolbar_left.button("← Back to inbox", key="back_to_inbox"):
            st.session_state.pop("selected_email_id", None)
            st.rerun()
        toolbar_right.caption(
            f"{total_emails} emails · Page {page_number} of {total_pages}"
        )
        render_started = time.perf_counter()
        show_email_detail(selected)
        print(
            f"[PERF] show_email_detail render: "
            f"{time.perf_counter() - render_started:.3f}s", flush=True,
        )
        return

    st.caption(f"{total_emails} emails · Page {page_number} of {total_pages}")
    previous_col, next_col, spacer_col = st.columns([1, 1, 5])
    if previous_col.button(
        "← Previous", disabled=page_number <= 1, use_container_width=True,
    ):
        st.session_state["_wingmate_inbox_page"] = page_number - 1
        st.rerun()
    if next_col.button(
        "Next →", disabled=page_number >= total_pages, use_container_width=True,
    ):
        st.session_state["_wingmate_inbox_page"] = page_number + 1
        st.rerun()

    if not emails:
        st.info("No emails match these filters.")
        return

    # Clean, Gmail-style message rows. Classification labels stay inside
    # the email detail view instead of cluttering the inbox list.
    with st.container(key="inbox_rows"):
        for email in emails:
            subject = html.escape(email.subject or "No subject")
            sender = html.escape(email.sender or "Unknown sender")
            preview_text = " ".join((email.body_text or "").split())
            preview = html.escape(
                preview_text[:115] + ("…" if len(preview_text) > 115 else "")
            )
            received = email.received_at.strftime(
                "%b %d") if email.received_at else ""

            sender_col, message_col, date_col = st.columns(
                [1.35, 5.0, 0.7], gap="small"
            )
            with sender_col:
                st.markdown(
                    f'<div class="inbox-sender">{sender}</div>',
                    unsafe_allow_html=True,
                )
            with message_col:
                row_label = f"{email.subject or 'No subject'}  ·  {preview_text[:115]}"
                if st.button(
                    row_label, key=f"open_{email.id}", use_container_width=True,
                ):
                    st.session_state["selected_email_id"] = str(email.id)
                    st.rerun()
            with date_col:
                st.markdown(
                    f'<div class="inbox-date">{received}</div>',
                    unsafe_allow_html=True,
                )


def actions_page(account):
    st.markdown('<div class="eyebrow">HUMAN REVIEW</div><h1>Action review</h1>',
                unsafe_allow_html=True)
    st.write(
        "Review the next steps Wingmate extracts. Nothing is executed automatically.")

    with db_session() as db:
        actions = list(
            db.scalars(
                select(EmailAction)
                .join(Email, Email.id == EmailAction.email_id)
                .options(selectinload(EmailAction.email))
                .where(Email.email_account_id == account.id)
                .order_by(EmailAction.created_at.desc())
            ).all()
        )

    filter_status = st.segmented_control(
        "Review status",
        ["All", "pending", "approved", "rejected"],
        default="pending",
    )

    if filter_status != "All":
        actions = [a for a in actions if a.approval_status == filter_status]

    st.caption(f"{len(actions)} action items")

    if not actions:
        st.info("No action items in this view.")
        return

    for action in actions:
        with st.container(border=True):
            email = action.email
            st.markdown(f"**{action.description}**")
            st.caption(
                f"From: {email.sender if email else 'Unknown'} · "
                f"Email: {email.subject if email else 'Unavailable'}"
            )
            a, b, c = st.columns(3)
            a.write(f"**Owner**  \n{action.owner_role or 'Unassigned'}")
            b.write(f"**Deadline**  \n{action.deadline or 'Not specified'}")
            c.write(f"**Status**  \n{action.approval_status.title()}")

            if action.approval_status == "pending":
                note = st.text_input(
                    "Review note",
                    key=f"action_note_{action.id}",
                )
                x, y = st.columns(2)
                if x.button("Approve", key=f"action_approve_{action.id}", type="primary"):
                    try:
                        with db_session() as db:
                            approve_action(db, action.id, note or None)
                            db.commit()
                        st.success("Approved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Approval failed: {type(exc).__name__}")
                if y.button("Reject", key=f"action_reject_{action.id}"):
                    try:
                        with db_session() as db:
                            reject_action(db, action.id, note or None)
                            db.commit()
                        st.success("Rejected.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Rejection failed: {type(exc).__name__}")


def settings_page(account):
    st.markdown('<div class="eyebrow">ACCOUNT</div><h1>Settings</h1>',
                unsafe_allow_html=True)
    st.markdown('<div class="detail-panel">', unsafe_allow_html=True)
    st.markdown("### Connected Gmail account")
    st.write(account.email_address)
    st.write(f"Status: {account.connection_status.title()}")
    st.write(f"Last sync: {account.last_synced_at or 'Never'}")
    st.caption(
        "Wingmate uses Gmail read access to retrieve and analyze your messages.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.warning(
        "Signing out ends your Wingmate browser session. "
        "It does not revoke Gmail access already granted to Wingmate."
    )
    if st.button("Sign out of Wingmate"):
        st.session_state.pop("wingmate_account_id", None)
        st.session_state.pop("wingmate_email", None)
        st.session_state.pop("selected_email_id", None)
        st.logout()


# Public, read-only sample workspace. It runs before authentication and has no DB access.
if st.session_state.get("_wingmate_demo_mode", False):
    demo_workspace()
    st.stop()

# Require persistent Google identity before accessing a Wingmate workspace.
if not getattr(st.user, "is_logged_in", False):
    st.markdown(
        '<div class="wm-brand"><span class="wm-mark">W</span>wingmate</div>',
        unsafe_allow_html=True,
    )
    connect_screen()
    st.stop()

# Handle Gmail OAuth return after Google identity has been restored.
handle_google_callback()

account = get_account()

if account is None:
    st.markdown(
        '<div class="wm-brand"><span class="wm-mark">W</span>wingmate</div>',
        unsafe_allow_html=True,
    )
    connect_screen()
    st.stop()

pending_page = st.session_state.pop("pending_navigation", None)
if pending_page in ["Overview", "Inbox", "Action review", "Settings"]:
    st.session_state["wingmate_navigation"] = pending_page

with st.sidebar:
    st.markdown("""
    <div class="wm-brand">
      <div class="wm-brand-row">
        <span class="wm-mark">
          <svg viewBox="0 0 40 40" width="29" height="29">
            <path d="M5 10 L13 29 L20 16 L27 29 L35 10"
              fill="none" stroke="#6840e8" stroke-width="4"
              stroke-linecap="round" stroke-linejoin="round"/>
            <path d="M20 16 Q26 12 32 8"
              fill="none" stroke="#a58df5" stroke-width="2.5"/>
          </svg>
        </span>
        <span class="wm-wordmark">wingmate</span>
      </div>
      <div class="wm-brand-tagline">Your inbox, in good hands.</div>
    </div>
    """, unsafe_allow_html=True)
    st.divider()

    page = st.radio(
        "Workspace",
        ["Inbox", "Overview", "Action review", "Settings"],
        index=0,
        label_visibility="collapsed",
        key="wingmate_navigation",
    )

    st.divider()
    st.markdown("**Connected account**")
    st.caption(account.email_address)
    st.caption(f"Status: {account.connection_status}")
    st.divider()

    if st.button("Synchronize Gmail", use_container_width=True):
        run_sync(account.id)
        clear_workspace_caches(account.id, clear_account=True)
        st.rerun()

    st.divider()
    st.markdown("""
    <div class="wm-dove-card">
      <div class="wm-dove">??</div>
      <div class="wm-dove-title">A calmer inbox starts here.</div>
      <div class="wm-dove-subtitle">Clear priorities. Thoughtful decisions.</div>
    </div>
    """, unsafe_allow_html=True)

if page == "Overview":
    dashboard(account)
elif page == "Inbox":
    inbox_page(account)
elif page == "Action review":
    actions_page(account)
elif page == "Settings":
    settings_page(account)
