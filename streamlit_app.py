import os
import time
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
    --bg: #10131b;
    --panel: #181d29;
    --panel2: #1e2432;
    --line: rgba(255,255,255,.075);
    --text: #edf0f7;
    --muted: #929bad;
    --purple: #a99aff;
    --green: #6dd6a5;
    --red: #ff858d;
    --amber: #f3c879;
}
.stApp {
    background: var(--bg);
    color: var(--text);
    font-family: 'DM Sans', sans-serif;
}
[data-testid="stHeader"] { background: transparent; }
.block-container {
    max-width: 1450px;
    padding: 2rem 2.5rem 4rem;
}
h1,h2,h3,h4 {
    font-family: 'Manrope', sans-serif;
    letter-spacing: -.7px;
}
h1 { font-size: 2rem !important; font-weight: 800 !important; }
h2 { font-size: 1.45rem !important; font-weight: 750 !important; }
h3 { font-size: 1.05rem !important; font-weight: 700 !important; }
p, label { color: var(--text); }
small, .muted { color: var(--muted); }
[data-testid="stSidebar"] {
    background: #141824;
    border-right: 1px solid var(--line);
}
[data-testid="stSidebar"] .block-container { padding: 1.5rem 1rem; }
[data-testid="stMetric"] {
    background: var(--panel);
    border: 1px solid var(--line);
    padding: 18px 20px;
    border-radius: 13px;
}
[data-testid="stMetricLabel"] { color: var(--muted); }
[data-testid="stMetricValue"] {
    color: var(--text);
    font-family: 'Manrope', sans-serif;
}
.stButton > button, .stLinkButton > a {
    border-radius: 9px;
    min-height: 42px;
    font-weight: 650;
    border: 1px solid var(--line);
}
.stButton > button[kind="primary"] {
    background: var(--purple);
    color: #171326;
    border: 0;
}
.stButton > button:hover { border-color: var(--purple); }
.stTextInput input, .stTextArea textarea, .stSelectbox [data-baseweb="select"] {
    background: var(--panel);
    border-color: var(--line);
    border-radius: 9px;
}
.wm-brand {
    font-family: 'Manrope', sans-serif;
    font-size: 24px;
    font-weight: 800;
    letter-spacing: -1px;
    padding: 8px 0 28px;
}
.wm-mark {
    display: inline-grid;
    place-items: center;
    width: 34px;
    height: 34px;
    border-radius: 10px;
    background: var(--purple);
    color: #171326;
    margin-right: 9px;
    font-weight: 900;
}
.eyebrow {
    color: var(--purple);
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 2px;
    text-transform: uppercase;
}
.hero {
    background: radial-gradient(ellipse at 85% 5%, rgba(169,154,255,.15), transparent 45%),
                linear-gradient(135deg,#1b2030,#151925);
    border: 1px solid var(--line);
    border-radius: 17px;
    padding: 28px 30px;
    margin-bottom: 22px;
}
.hero p { color: var(--muted); max-width: 650px; line-height: 1.7; }
.email-card {
    background: var(--panel);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 15px 17px;
    margin-bottom: 9px;
}
.email-subject { font-weight: 700; font-size: 14px; }
.email-meta { color: var(--muted); font-size: 12px; margin-top: 5px; }
.pill {
    display: inline-block;
    padding: 4px 9px;
    border-radius: 20px;
    background: #292d40;
    color: #c9c2ff;
    font-size: 10px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: .5px;
}
.pill-red { background: rgba(255,133,141,.13); color: var(--red); }
.pill-amber { background: rgba(243,200,121,.13); color: var(--amber); }
.pill-green { background: rgba(109,214,165,.13); color: var(--green); }
.detail-panel {
    background: var(--panel);
    border: 1px solid var(--line);
    border-radius: 14px;
    padding: 20px;
}
hr { border-color: var(--line); }
[data-testid="stExpander"] {
    background: var(--panel);
    border: 1px solid var(--line);
    border-radius: 10px;
}
footer { visibility: hidden; }
@media(max-width:800px) {
    .block-container { padding: 1rem .8rem 3rem; }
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
):
    started = time.perf_counter()

    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))

    account_key = str(account_id)
    search_key = (search_text or "").strip().casefold()
    category_key = category or "All"
    urgency_key = urgency or "All"

    cache_key = (
        account_key,
        category_key,
        urgency_key,
        search_key,
        page,
        page_size,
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


def get_email_count(account_id, category=None, urgency=None, search_text=""):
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
        st.markdown("#### Extracted entities")
        for item in intel.entities:
            st.write(item)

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

    st.markdown(
        f'<div class="eyebrow">YOUR WORKSPACE</div><h1>Good to see you.</h1>'
        f'<p style="color:#929bad">Here is what is happening in {account.email_address}.</p>',
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total emails", total)
    c2.metric("Analyzed", analyzed, f"{total - analyzed} awaiting analysis")
    c3.metric("High urgency", urgent)
    c4.metric("Pending actions", pending)

    st.markdown("<br>", unsafe_allow_html=True)
    left, right = st.columns([1.35, .65], gap="large")

    with left:
        st.markdown("### Priority inbox")
        emails = get_priority_emails(account_id)

        if not emails:
            st.info("Your inbox is empty. Synchronize Gmail to get started.")
        for email in emails:
            label, css = priority_label(email)
            score = (
                email.intelligence.priority_score
                if email.intelligence else "—"
            )
            st.markdown(
                f'<div class="email-card"><span class="{css}">{label}</span>'
                f'<div class="email-subject">{email.subject or "No subject"}</div>'
                f'<div class="email-meta">{email.sender} · Priority {score}</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("Open email", key=f"dash_{email.id}"):
                st.session_state["selected_email_id"] = str(email.id)
                st.session_state["pending_navigation"] = "Inbox"
                st.rerun()

    with right:
        st.markdown("### Workspace activity")
        st.markdown('<div class="detail-panel">', unsafe_allow_html=True)
        st.write("**Connected account**")
        st.write(account.email_address)
        st.write("**Connection status**")
        st.write(account.connection_status.title())
        st.write("**Last synchronized**")
        st.write(str(account.last_synced_at or "Not synchronized yet"))
        st.divider()
        if st.button("Synchronize inbox", type="primary", use_container_width=True):
            run_sync(account_id)
            clear_workspace_caches(account_id, clear_account=True)
            st.rerun()
        if st.button("Analyze unprocessed emails", use_container_width=True):
            analyze_pending(account_id)
            clear_workspace_caches(account_id)
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)


def inbox_page(account):
    st.markdown(
        '<div class="eyebrow">EMAIL MANAGEMENT</div><h1>Your inbox</h1>',
        unsafe_allow_html=True,
    )

    controls = st.columns([1.5, 1, 1, .8])

    search_text = controls[0].text_input(
        "Search emails",
        placeholder="Sender, subject, or content",
    )

    category = controls[1].selectbox(
        "Category",
        ["All", "client", "candidate", "promotion", "meeting", "important", "other"],
    )

    urgency = controls[2].selectbox(
        "Urgency",
        ["All", "critical", "high", "medium", "low"],
    )

    if controls[3].button("Sync now", type="primary", use_container_width=True):
        run_sync(account.id)
        clear_workspace_caches(account.id, clear_account=True)
        st.rerun()

    # Reset to the first page whenever the filters change.
    filter_signature = (
        (search_text or "").strip().casefold(),
        category,
        urgency,
    )

    if st.session_state.get("_wingmate_inbox_filter_signature") != filter_signature:
        st.session_state["_wingmate_inbox_filter_signature"] = filter_signature
        st.session_state["_wingmate_inbox_page"] = 1

    page_size = 30
    page_number = st.session_state.get("_wingmate_inbox_page", 1)

    total_emails = get_email_count(
        account.id,
        category,
        urgency,
        search_text,
    )

    total_pages = max(1, (total_emails + page_size - 1) // page_size)

    if page_number > total_pages:
        page_number = total_pages
        st.session_state["_wingmate_inbox_page"] = page_number

    emails = get_emails(
        account.id,
        category,
        urgency,
        search_text,
        page=page_number,
        page_size=page_size,
    )

    left, right = st.columns([.95, 1.35], gap="large")

    with left:
        st.caption(
            f"{total_emails} emails ? Page {page_number} of {total_pages}"
        )

        previous_col, next_col = st.columns(2)

        if previous_col.button(
            "? Previous",
            disabled=page_number <= 1,
            use_container_width=True,
        ):
            st.session_state["_wingmate_inbox_page"] = page_number - 1
            st.rerun()

        if next_col.button(
            "Next ?",
            disabled=page_number >= total_pages,
            use_container_width=True,
        ):
            st.session_state["_wingmate_inbox_page"] = page_number + 1
            st.rerun()

        if not emails:
            st.info("No emails match these filters.")

        for email in emails:
            label, css = priority_label(email)
            score = (
                email.intelligence.priority_score
                if email.intelligence
                else "?"
            )

            st.markdown(
                f'<div class="email-card"><span class="{css}">{label}</span>'
                f'<div class="email-subject">{email.subject or "No subject"}</div>'
                f'<div class="email-meta">{email.sender}</div>'
                f'<div class="email-meta">{email.received_at} ? Score: {score}</div></div>',
                unsafe_allow_html=True,
            )

            if st.button(
                "View details",
                key=f"open_{email.id}",
                use_container_width=True,
            ):
                st.session_state["selected_email_id"] = str(email.id)
                st.rerun()

    with right:
        selected_id = st.session_state.get("selected_email_id")
        selected = None

        if selected_id:
            selected = get_email_detail(account.id, selected_id)

        if selected is None and emails:
            selected = get_email_detail(account.id, emails[0].id)

            if selected:
                st.session_state["selected_email_id"] = str(selected.id)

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
                '<div class="detail-panel">Select an email to inspect its intelligence.</div>',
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



st.write("LOGIN DIAGNOSTICS")
st.write("is_logged_in:", bool(getattr(st.user, "is_logged_in", False)))
st.write("email available:", bool(getattr(st.user, "email", None)))
st.write("name available:", bool(getattr(st.user, "name", None)))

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
    st.markdown(
        '<div class="wm-brand"><span class="wm-mark">W</span>wingmate</div>',
        unsafe_allow_html=True,
    )
    st.caption("BUSINESS EMAIL INTELLIGENCE")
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
    st.caption("Your inbox. Better understood.")

if page == "Overview":
    dashboard(account)
elif page == "Inbox":
    inbox_page(account)
elif page == "Action review":
    actions_page(account)
elif page == "Settings":
    settings_page(account)
