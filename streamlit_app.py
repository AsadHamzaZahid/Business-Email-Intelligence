import os
import time
from datetime import date, datetime, time as datetime_time, timedelta
from uuid import UUID
from pathlib import Path
from dotenv import load_dotenv


load_dotenv()

import streamlit as st

# Load deployment secrets before importing backend configuration.
try:
    for key, value in st.secrets.items():
        if not isinstance(value, dict):
            os.environ.setdefault(key.upper(), str(value))
except Exception:
    pass

from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload, load_only, joinedload
from googleapiclient.discovery import build

from backend.core.config import settings
from backend.database.connection import SessionLocal
from backend.models import EmailAccount, Email, EmailIntelligence, EmailAction
from backend.services.google_oauth import create_google_flow, create_oauth_state, read_oauth_state, generate_code_verifier
from backend.services.google_account import save_google_credentials
from backend.services.gmail_sync import sync_gmail_account
from backend.services.email_processing_service import process_email
from backend.services.email_action_service import (
    approve_action,
    reject_action,
    edit_action,
)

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

.email-card {
    background: #ffffff;
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 14px 15px;
    margin-bottom: 8px;
    transition: border-color .15s ease, background .15s ease;
}

.email-card:hover {
    border-color: #c7b9fa;
    background: #fcfbff;
}

.email-subject {
    color: var(--text);
    font-weight: 700;
    font-size: 14px;
}

.email-meta {
    color: var(--muted);
    font-size: 12px;
    margin-top: 5px;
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

    account_key = str(account_id)
    search_key = (search_text or "").strip().casefold()
    category_key = category or "All"
    urgency_key = urgency or "All"
    department_key = department or "All"
    date_from_key = date_from.isoformat() if date_from else None
    date_to_key = date_to.isoformat() if date_to else None

    cache_key = (
        account_key, category_key, urgency_key, department_key,
        date_from_key, date_to_key, priority_view, search_key, page, page_size,
    )

    cached, hit = _workspace_cache_get("emails", cache_key)

    if hit:
        print(
            f"[PERF] get_emails: CACHE HIT, "
            f"page={page}, rows={len(cached)}, "
            f"total={time.perf_counter() - started:.3f}s",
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
                Email.received_at,
                Email.body_text,
                Email.is_deleted,
            ),
            selectinload(Email.intelligence),
        )
        .where(
            Email.email_account_id == account_id,
            Email.is_deleted.is_(False),
        )
    )

    if category and category != "All":
        query = query.where(
            Email.intelligence.has(
                EmailIntelligence.category.ilike(category)
            )
        )

    if urgency and urgency != "All":
        query = query.where(
            Email.intelligence.has(
                EmailIntelligence.urgency.ilike(urgency)
            )
        )

    if department and department != "All":
        query = query.where(
            Email.intelligence.has(
                EmailIntelligence.department.ilike(f"%{department}%")
            )
        )

    if priority_view == "Urgent":
        query = query.where(
            Email.intelligence.has(
                EmailIntelligence.urgency.in_(["critical", "high"])
            )
        )
    elif priority_view == "Important":
        query = query.where(
            Email.intelligence.has(
                or_(
                    EmailIntelligence.urgency == "medium",
                    EmailIntelligence.priority_score >= 50,
                )
            )
        )

    if date_from:
        query = query.where(
            Email.received_at >= datetime.combine(date_from, datetime_time.min)
        )
    if date_to:
        query = query.where(
            Email.received_at < datetime.combine(
                date_to + timedelta(days=1), datetime_time.min
            )
        )

    if search_key:
        term = f"%{search_key}%"
        query = query.where(
            or_(
                Email.sender.ilike(term),
                Email.subject.ilike(term),
                Email.body_text.ilike(term),
            )
        )

    query = (
        query
        .order_by(Email.received_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    with db_session() as db:
        rows = list(db.scalars(query).all())

    _workspace_cache_set("emails", cache_key, rows)

    print(
        f"[PERF] get_emails: DB QUERY, "
        f"page={page}, page_size={page_size}, "
        f"rows={len(rows)}, "
        f"total={time.perf_counter() - started:.3f}s",
        flush=True,
    )

    return rows


def get_email_count(
    account_id, category=None, urgency=None, search_text="",
    department=None, date_from=None, date_to=None, priority_view="All",
):
    started = time.perf_counter()

    query = (
        select(func.count(Email.id))
        .where(
            Email.email_account_id == account_id,
            Email.is_deleted.is_(False),
        )
    )

    if category and category != "All":
        query = query.where(
            Email.intelligence.has(
                EmailIntelligence.category.ilike(category)
            )
        )

    if urgency and urgency != "All":
        query = query.where(
            Email.intelligence.has(
                EmailIntelligence.urgency.ilike(urgency)
            )
        )

    if department and department != "All":
        query = query.where(
            Email.intelligence.has(
                EmailIntelligence.department.ilike(f"%{department}%")
            )
        )

    if priority_view == "Urgent":
        query = query.where(
            Email.intelligence.has(
                EmailIntelligence.urgency.in_(["critical", "high"])
            )
        )
    elif priority_view == "Important":
        query = query.where(
            Email.intelligence.has(
                or_(
                    EmailIntelligence.urgency == "medium",
                    EmailIntelligence.priority_score >= 50,
                )
            )
        )

    if date_from:
        query = query.where(
            Email.received_at >= datetime.combine(date_from, datetime_time.min)
        )
    if date_to:
        query = query.where(
            Email.received_at < datetime.combine(
                date_to + timedelta(days=1), datetime_time.min
            )
        )

    search_key = (search_text or "").strip().casefold()

    if search_key:
        term = f"%{search_key}%"
        query = query.where(
            or_(
                Email.sender.ilike(term),
                Email.subject.ilike(term),
                Email.body_text.ilike(term),
            )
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

        analyzed = db.scalar(
            select(func.count(EmailIntelligence.id))
            .join(Email, Email.id == EmailIntelligence.email_id)
            .where(
                Email.email_account_id == account_id,
                Email.is_deleted.is_(False),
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


def analyze_pending(account_id, batch_size=10):
    with db_session() as db:
        pending_ids = list(
            db.scalars(
                select(Email.id)
                .outerjoin(
                    EmailIntelligence,
                    EmailIntelligence.email_id == Email.id,
                )
                .where(
                    Email.email_account_id == account_id,
                    Email.is_deleted.is_(False),
                    EmailIntelligence.id.is_(None),
                )
                .order_by(Email.received_at.desc())
                .limit(batch_size)
            ).all()
        )

    if not pending_ids:
        st.info("All currently available emails have been analyzed.")
        return

    progress = st.progress(0)
    status = st.empty()
    completed = 0
    failures = 0

    for index, email_id in enumerate(pending_ids, start=1):
        status.write(f"Analyzing email {index} of {len(pending_ids)}...")
        try:
            with db_session() as db:
                process_email(session=db, email_id=email_id)
                db.commit()
            completed += 1
        except Exception:
            failures += 1
        progress.progress(index / len(pending_ids))

    status.empty()
    st.success(f"Analysis complete: {completed} successful, {failures} failed.")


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

    if not intel:
        st.info("This email has not been analyzed yet.")
        if st.button("Analyze this email", type="primary", key=f"analyze_{email.id}"):
            with st.spinner("Analyzing email..."):
                try:
                    with db_session() as db:
                        process_email(session=db, email_id=email.id)
                        db.commit()
                    clear_workspace_caches(email.email_account_id)
                    st.success("Analysis completed.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Analysis failed: {type(exc).__name__}")
        st.markdown("**Original email**")
        st.write(email.body_text or "No readable email body.")
        st.markdown("</div>", unsafe_allow_html=True)
        return

    if st.button(
        "Reanalyse email",
        key=f"reanalyze_{email.id}",
        help="Run a fresh analysis while preserving existing action review decisions.",
    ):
        with st.spinner("Reanalysing email..."):
            try:
                with db_session() as db:
                    process_email(session=db, email_id=email.id)
                    db.commit()

                clear_workspace_caches(email.email_account_id)
                st.success(
                    "Analysis refreshed. Existing action decisions were preserved."
                )
                st.rerun()

            except Exception as exc:
                st.error(f"Reanalysis failed: {type(exc).__name__}")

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
                        st.error(f"Could not approve action: {type(exc).__name__}")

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
                        st.error(f"Could not reject action: {type(exc).__name__}")

    with st.expander("View original email"):
        st.write(email.body_text or "No readable email body.")

    st.markdown("</div>", unsafe_allow_html=True)


def connect_screen():
    st.markdown("""
    <div class="hero">
        <div class="eyebrow">BUSINESS EMAIL INTELLIGENCE</div>
        <h1>Your inbox deserves a second brain.</h1>
        <p>
            Wingmate organizes business email, identifies what needs attention,
            extracts important details, and helps you review the next steps.
            Your decisions stay yours.
        </p>
    </div>
    """, unsafe_allow_html=True)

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


def dashboard(account):
    account_id = account.id
    total, analyzed, pending, urgent = get_counts(account_id)
    awaiting = max(0, total - analyzed)

    st.markdown(
        '<div class="eyebrow">YOUR WORKSPACE</div>'
        '<h1>Overview</h1>'
        '<p style="color:#73738f">Your inbox, in good hands.</p>',
        unsafe_allow_html=True,
    )

    metric_cols = st.columns(4)
    metric_cols[0].metric("Emails to review", awaiting)
    metric_cols[1].metric("High priority", urgent)
    metric_cols[2].metric("Analyzed", analyzed)
    metric_cols[3].metric("Actions pending", pending)

    st.write("")

    sync_col, analyze_col, account_col = st.columns([1, 1, 2])

    with sync_col:
        if st.button(
            "Synchronize Gmail",
            type="primary",
            use_container_width=True,
            key="overview_sync",
        ):
            run_sync(account_id)
            clear_workspace_caches(account_id, clear_account=True)
            st.rerun()

    with analyze_col:
        if st.button(
            "Analyze new emails",
            use_container_width=True,
            key="overview_analyze",
        ):
            analyze_pending(account_id)
            clear_workspace_caches(account_id)
            st.rerun()

    with account_col:
        st.caption(
            f"Connected account: {account.email_address} "
            f"? {account.connection_status.title()}"
        )

    st.divider()
    st.markdown("### Inbox")

    left, right = st.columns([0.95, 1.45], gap="large")
    emails = get_priority_emails(account_id, limit=8)

    with left:
        st.caption("Your most important recent emails")

        if not emails:
            st.info("Your inbox is empty. Synchronize Gmail to get started.")

        selected_id = st.session_state.get("overview_selected_email_id")
        email_ids = {str(email.id) for email in emails}

        if selected_id not in email_ids:
            selected_id = str(emails[0].id) if emails else None
            st.session_state["overview_selected_email_id"] = selected_id

        for email in emails:
            label, css = priority_label(email)
            score = (
                email.intelligence.priority_score
                if email.intelligence else "?"
            )

            st.markdown(
                f'<div class="email-card">'
                f'<span class="{css}">{label}</span>'
                f'<div class="email-subject">{email.subject or "No subject"}</div>'
                f'<div class="email-meta">{email.sender}</div>'
                f'<div class="email-meta">Priority score: {score}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            if st.button(
                "Open email",
                key=f"overview_open_{email.id}",
                use_container_width=True,
                type="primary" if str(email.id) == selected_id else "secondary",
            ):
                st.session_state["overview_selected_email_id"] = str(email.id)
                st.rerun()

        if st.button("View all emails", use_container_width=True):
            st.session_state["pending_navigation"] = "Inbox"
            st.rerun()

    with right:
        selected = (
            get_email_detail(account_id, selected_id)
            if selected_id else None
        )

        if selected:
            show_email_detail(selected)
        else:
            st.info("Your selected email will appear here.")


def inbox_page(account):
    st.markdown(
        '<div class="eyebrow">EMAIL MANAGEMENT</div><h1>Your inbox</h1>',
        unsafe_allow_html=True,
    )

    departments = [
        "All", "Clients", "Recruitment", "Meetings", "Finance",
        "Operations", "Technical", "Promotions", "Other",
    ]
    quick_views = [
        "All emails", "Urgent", "Important", "Clients", "Recruitment",
        "Meetings", "Finance", "Operations", "Technical", "Promotions", "Other",
    ]

    nav_col, search_col, date_col, sync_col = st.columns([1.15, 1.7, 1.15, .75])
    quick_view = nav_col.selectbox(
        "Inbox view", quick_views, key="inbox_quick_view"
    )
    search_text = search_col.text_input(
        "Search emails", placeholder="Sender, subject, or content",
        key="inbox_search",
    )
    date_filter = date_col.selectbox(
        "Date received",
        ["Any time", "Last 3 days", "Last 7 days", "Last 30 days",
         "This month", "Older than one month", "Custom range"],
        key="inbox_date_filter",
    )

    date_from = None
    date_to = None
    today = date.today()
    if date_filter == "Last 3 days":
        date_from = today - timedelta(days=2)
        date_to = today
    elif date_filter == "Last 7 days":
        date_from = today - timedelta(days=6)
        date_to = today
    elif date_filter == "Last 30 days":
        date_from = today - timedelta(days=29)
        date_to = today
    elif date_filter == "This month":
        date_from = today.replace(day=1)
        date_to = today
    elif date_filter == "Older than one month":
        date_to = today - timedelta(days=31)
    elif date_filter == "Custom range":
        range_cols = st.columns(2)
        date_from = range_cols[0].date_input(
            "From", value=today - timedelta(days=7), key="inbox_custom_from"
        )
        date_to = range_cols[1].date_input(
            "To", value=today, key="inbox_custom_to"
        )
        if date_from > date_to:
            st.error("The start date must be on or before the end date.")
            return

    department = quick_view if quick_view in departments and quick_view != "All" else None
    priority_view = quick_view if quick_view in ("Urgent", "Important") else "All"

    # Preserve category refinement as an optional secondary filter.
    with st.expander("More filters", expanded=False):
        extra_cols = st.columns(2)
        category = extra_cols[0].selectbox(
            "Email category",
            ["All", "client", "candidate", "promotion", "meeting", "important", "other"],
            key="inbox_category",
        )
        urgency = extra_cols[1].selectbox(
            "Urgency level", ["All", "critical", "high", "medium", "low"],
            key="inbox_urgency",
        )

    if sync_col.button("Sync now", type="primary", use_container_width=True):
        run_sync(account.id)
        clear_workspace_caches(account.id, clear_account=True)
        st.rerun()

    filter_signature = (
        quick_view, (search_text or "").strip().casefold(), date_filter,
        date_from, date_to, category, urgency,
    )
    if st.session_state.get("_wingmate_inbox_filter_signature") != filter_signature:
        st.session_state["_wingmate_inbox_filter_signature"] = filter_signature
        st.session_state["_wingmate_inbox_page"] = 1
        st.session_state.pop("selected_email_id", None)

    page_size = 30
    page_number = st.session_state.get("_wingmate_inbox_page", 1)
    total_emails = get_email_count(
        account.id, category, urgency, search_text,
        department=department, date_from=date_from, date_to=date_to,
        priority_view=priority_view,
    )
    total_pages = max(1, (total_emails + page_size - 1) // page_size)
    page_number = min(page_number, total_pages)
    st.session_state["_wingmate_inbox_page"] = page_number

    emails = get_emails(
        account.id, category, urgency, search_text,
        page=page_number, page_size=page_size,
        department=department, date_from=date_from, date_to=date_to,
        priority_view=priority_view,
    )

    st.caption(f"{total_emails:,} emails · {quick_view} · Page {page_number} of {total_pages}")
    left, right = st.columns([.95, 1.4], gap="large")

    with left:
        previous_col, next_col = st.columns(2)
        if previous_col.button("← Previous", disabled=page_number <= 1, use_container_width=True):
            st.session_state["_wingmate_inbox_page"] = page_number - 1
            st.rerun()
        if next_col.button("Next →", disabled=page_number >= total_pages, use_container_width=True):
            st.session_state["_wingmate_inbox_page"] = page_number + 1
            st.rerun()

        if not emails:
            st.info("No emails match these filters.")

        for email in emails:
            label, css = priority_label(email)
            selected = str(email.id) == st.session_state.get("selected_email_id")
            preview = (email.body_text or "").strip().replace("\\n", " ")
            preview = " ".join(preview.split())[:115]
            st.markdown(
                f'<div class="email-card">'
                f'<span class="{css}">{label}</span>'
                f'<div class="email-subject">{email.subject or "No subject"}</div>'
                f'<div class="email-meta">{email.sender} · {email.received_at}</div>'
                f'<div class="email-meta">{preview}</div></div>',
                unsafe_allow_html=True,
            )
            if st.button(
                "Open email", key=f"open_{email.id}",
                type="primary" if selected else "secondary",
                use_container_width=True,
            ):
                st.session_state["selected_email_id"] = str(email.id)
                st.rerun()

    with right:
        selected_id = st.session_state.get("selected_email_id")
        visible_ids = {str(email.id) for email in emails}
        if selected_id not in visible_ids:
            selected_id = str(emails[0].id) if emails else None
            if selected_id:
                st.session_state["selected_email_id"] = selected_id
            else:
                st.session_state.pop("selected_email_id", None)

        selected = get_email_detail(account.id, selected_id) if selected_id else None
        if selected:
            render_started = time.perf_counter()
            show_email_detail(selected)
            print(
                f"[PERF] show_email_detail render: "
                f"{time.perf_counter() - render_started:.3f}s",
                flush=True,
            )
        else:
            st.markdown(
                '<div class="detail-panel">Select an email to inspect its original message and intelligence.</div>',
                unsafe_allow_html=True,
            )


def actions_page(account):
    st.markdown('<div class="eyebrow">HUMAN REVIEW</div><h1>Action review</h1>', unsafe_allow_html=True)
    st.write("Review the next steps Wingmate extracts. Nothing is executed automatically.")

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
    st.markdown('<div class="eyebrow">ACCOUNT</div><h1>Settings</h1>', unsafe_allow_html=True)
    st.markdown('<div class="detail-panel">', unsafe_allow_html=True)
    st.markdown("### Connected Gmail account")
    st.write(account.email_address)
    st.write(f"Status: {account.connection_status.title()}")
    st.write(f"Last sync: {account.last_synced_at or 'Never'}")
    st.caption("Wingmate uses Gmail read access to retrieve and analyze your messages.")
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
        ["Overview", "Inbox", "Action review", "Settings"],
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

    if st.button("Analyze new emails", use_container_width=True):
        analyze_pending(account.id)
        clear_workspace_caches(account.id)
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
