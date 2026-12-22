import os
from pathlib import Path

import streamlit as st

# Load Streamlit Cloud secrets into environment variables before
# importing the existing backend configuration and services.
try:
    for key, value in st.secrets.items():
        if not isinstance(value, dict):
            os.environ.setdefault(key.upper(), str(value))
except Exception:
    pass

from backend.services.auth_service import (
    authenticate_admin,
    InvalidAdminCredentialsError,
)
from backend.services.login_rate_limiter import (
    get_login_block_seconds,
    record_failed_login,
    reset_login_attempts,
)

st.set_page_config(
    page_title="Wingmate | Business Email Intelligence",
    page_icon="W",
    layout="wide",
    initial_sidebar_state="collapsed",
)

BASE_DIR = Path(__file__).parent
CSS_PATH = BASE_DIR / "frontend" / "styles.css"

# Reuse the existing frontend stylesheet.
existing_css = CSS_PATH.read_text(encoding="utf-8-sig") if CSS_PATH.exists() else ""

st.markdown(
    f"""
    <style>
    {existing_css}

    .stApp {{
        background: #10131c;
        color: #edf0f7;
    }}

    [data-testid="stHeader"] {{
        background: transparent;
    }}

    .block-container {{
        max-width: 1250px;
        padding: 3rem 4rem;
    }}

    [data-testid="stTextInput"] label {{
        color: #dce0eb;
        font-size: 13px;
        font-weight: 600;
    }}

    [data-testid="stTextInput"] input {{
        background: #181c29;
        color: #edf0f7;
        border: 1px solid rgba(255,255,255,.09);
        border-radius: 9px;
        min-height: 49px;
    }}

    [data-testid="stTextInput"] input:focus {{
        border-color: #a99aff;
        box-shadow: 0 0 0 2px rgba(169,154,255,.15);
    }}

    [data-testid="stFormSubmitButton"] button {{
        background: #a99aff;
        color: #171326;
        border: none;
        border-radius: 9px;
        min-height: 49px;
        font-weight: 700;
        width: 100%;
    }}

    [data-testid="stFormSubmitButton"] button:hover {{
        background: #b9adff;
        color: #171326;
    }}

    .brand-panel {{
        min-height: 560px;
        padding: 45px 35px;
        border-radius: 16px;
        background:
            radial-gradient(ellipse at 15% 85%, rgba(119,96,211,.19), transparent 48%),
            linear-gradient(145deg, #1a1d2b, #11141e 70%);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }}

    .brand {{
        font-size: 21px;
        font-weight: 700;
        letter-spacing: -.7px;
    }}

    .brand-mark {{
        display: inline-grid;
        place-items: center;
        width: 36px;
        height: 36px;
        margin-right: 10px;
        border-radius: 11px;
        color: #171326;
        background: #a99aff;
        font-weight: 800;
    }}

    .brand-message {{
        margin-top: 100px;
        margin-bottom: 80px;
    }}

    .eyebrow {{
        color: #a99aff;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 2px;
    }}

    .brand-message h1 {{
        margin: 22px 0;
        font-size: clamp(38px, 4vw, 62px);
        line-height: 1.08;
        letter-spacing: -3px;
        color: #edf0f7;
    }}

    .brand-message h1 span {{
        color: #a99aff;
    }}

    .brand-message p {{
        max-width: 410px;
        color: #a8adbc;
        font-size: 15px;
        line-height: 1.8;
    }}

    .brand-footer {{
        color: #737b8d;
        font-size: 12px;
    }}

    .login-heading h2 {{
        color: #edf0f7;
        font-size: 34px;
        letter-spacing: -1.2px;
        margin-bottom: 8px;
    }}

    .login-heading p {{
        color: #9299aa;
        font-size: 14px;
        line-height: 1.6;
    }}

    .security-note {{
        color: #81899a;
        font-size: 11px;
        text-align: center;
        margin-top: 25px;
    }}

    @media (max-width: 760px) {{
        .block-container {{
            padding: 1.5rem 1rem;
        }}

        .brand-panel {{
            min-height: 300px;
        }}

        .brand-message {{
            margin: 45px 0;
        }}
    }}
    </style>
    """,
    unsafe_allow_html=True,
)

# Existing login limiter is reused. This is a single-admin
# application, so the Streamlit login shares one limiter key.
LOGIN_KEY = "streamlit-admin"

if "wingmate_token" not in st.session_state:
    st.session_state.wingmate_token = None

if "wingmate_authenticated" not in st.session_state:
    st.session_state.wingmate_authenticated = False


if st.session_state.wingmate_authenticated:
    st.title("Welcome to Wingmate")
    st.success("Authentication successful.")
    st.write("Your secure session is active.")

    if st.button("Sign out"):
        st.session_state.wingmate_token = None
        st.session_state.wingmate_authenticated = False
        st.rerun()

else:
    left, right = st.columns([1, 1], gap="large")

    with left:
        st.markdown(
            """
            <div class="brand-panel">
                <div class="brand">
                    <span class="brand-mark">W</span> wingmate
                </div>

                <div class="brand-message">
                    <span class="eyebrow">
                        BUSINESS EMAIL INTELLIGENCE
                    </span>
                    <h1>Your inbox,<br>with a clearer<br>
                    <span>perspective.</span></h1>
                    <p>
                        Understand what matters, identify what needs
                        attention, and keep important decisions in
                        your hands.
                    </p>
                </div>

                <div class="brand-footer">
                    Intelligence for your everyday workflow.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with right:
        st.markdown(
            """
            <div class="login-heading">
                <span class="eyebrow">YOUR WORKSPACE</span>
                <h2>Welcome back</h2>
                <p>
                    Sign in to access your email intelligence workspace.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.form("wingmate_login"):
            username = st.text_input(
                "Username",
                placeholder="Enter your username",
            )

            password = st.text_input(
                "Password",
                type="password",
                placeholder="Enter your password",
            )

            submitted = st.form_submit_button("Sign in")

        if submitted:
            if not username.strip() or not password:
                st.error("Enter your username and password.")

            else:
                blocked_seconds = get_login_block_seconds(LOGIN_KEY)

                if blocked_seconds:
                    st.error(
                        f"Too many failed attempts. Try again in "
                        f"{blocked_seconds} seconds."
                    )
                else:
                    try:
                        token = authenticate_admin(
                            username=username.strip(),
                            password=password,
                        )

                        reset_login_attempts(LOGIN_KEY)
                        st.session_state.wingmate_token = token
                        st.session_state.wingmate_authenticated = True
                        st.rerun()

                    except InvalidAdminCredentialsError:
                        record_failed_login(LOGIN_KEY)
                        st.error("Invalid username or password.")

        st.markdown(
            """
            <div class="security-note">
                ● Secure access to your private workspace
            </div>
            """,
            unsafe_allow_html=True,
        )
