import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from sqlalchemy.orm import Session
from backend.core.config import settings

from backend.database.dependencies import get_db
from backend.services.google_account import save_google_credentials
from backend.services.google_oauth import (
    create_authorization_url,
    create_google_flow,
)


router = APIRouter(
    prefix="/auth/google",
    tags=["Google OAuth"],
)


@router.get("/connect")
def connect_google():
    authorization_url, state, code_verifier = (
        create_authorization_url()
    )

    response = RedirectResponse(
        url=authorization_url,
        status_code=302,
    )

    response.set_cookie(
        key="google_oauth_state",
        value=state,
        httponly=True,
        secure=settings.google_cookie_secure,
        samesite="lax",
        max_age=600,
    )

    response.set_cookie(
        key="google_oauth_code_verifier",
        value=code_verifier,
        httponly=True,
        secure=settings.google_cookie_secure,
        samesite="lax",
        max_age=600,
    )

    return response


@router.get("/callback")
def google_callback(
    request: Request,
    db: Session = Depends(get_db),
):
    returned_state = request.query_params.get("state")
    stored_state = request.cookies.get("google_oauth_state")

    stored_verifier = request.cookies.get(
        "google_oauth_code_verifier"
    )

    if (
        not returned_state
        or not stored_state
        or not secrets.compare_digest(
            returned_state,
            stored_state,
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid OAuth state.",
        )

    if not stored_verifier:
        raise HTTPException(
            status_code=400,
            detail="Missing PKCE code verifier.",
        )

    if request.query_params.get("error"):
        raise HTTPException(
            status_code=400,
            detail="Google authorization was denied or failed.",
        )

    flow = create_google_flow(
        state=stored_state,
        code_verifier=stored_verifier,
    )

    try:
        flow.fetch_token(
            authorization_response=str(request.url),
        )

    except Exception as exc:
        print(
            f"OAuth token exchange failed: {type(exc).__name__}"
        )

        raise HTTPException(
            status_code=400,
            detail="Google token exchange failed.",
        ) from None

    try:
        # Build an authenticated Gmail API client.
        gmail = build(
            "gmail",
            "v1",
            credentials=flow.credentials,
            cache_discovery=False,
        )

        # Identify the actual authenticated Gmail account.
        profile = gmail.users().getProfile(
            userId="me"
        ).execute()

        email_address = profile.get("emailAddress")

        if not email_address:
            raise ValueError(
                "Google did not return a Gmail address."
            )

        # Persist encrypted credentials and account details.
        account = save_google_credentials(
            db=db,
            email_address=email_address,
            credentials=flow.credentials,
        )

        print(
            f"Google account connected: {account.email_address}"
        )

    except HttpError as exc:
        print(
            f"Gmail API request failed: HTTP {exc.resp.status}"
        )

        raise HTTPException(
            status_code=502,
            detail="Could not retrieve the Google account profile.",
        ) from None

    except Exception as exc:
        print(
            f"Google account persistence failed: "
            f"{type(exc).__name__}"
        )

        raise HTTPException(
            status_code=500,
            detail="Could not save Google account credentials.",
        ) from None

    result = RedirectResponse(
        url="/docs",
        status_code=303,
    )

    result.delete_cookie(
        key="google_oauth_state",
        httponly=True,
        secure=settings.google_cookie_secure,
        samesite="lax",
    )

    result.delete_cookie(
        key="google_oauth_code_verifier",
        httponly=True,
        secure=settings.google_cookie_secure,
        samesite="lax",
    )

    result.headers["X-OAuth-Status"] = "authorized"

    return result
