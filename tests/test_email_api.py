from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.auth_dependencies import require_admin
from backend.database.base import Base
from backend.database.dependencies import get_db
from backend.main import app
from backend.models.email import Email
from backend.models.email_account import EmailAccount
from backend.models.email_thread import EmailThread
from backend.schemas.email_intelligence import (
    ActionItem,
    BusinessImpact,
    Department,
    EmailCategory,
    EmailIntelligenceOutput,
    SenderType,
    Urgency,
)
from backend.services.email_intelligence_service import EmailIntelligenceResult


@pytest.fixture
def api_client():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)

    with Session(engine, expire_on_commit=False) as db:
        def override_get_db():
            yield db

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[require_admin] = lambda: "test-admin"

        try:
            with TestClient(app) as client:
                yield client, db
        finally:
            app.dependency_overrides.clear()
            db.rollback()

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def create_test_email(db: Session) -> Email:
    account = EmailAccount(
        email_address="test@example.com",
        provider="gmail",
    )
    db.add(account)
    db.flush()

    thread = EmailThread(
        email_account_id=account.id,
        gmail_thread_id="test-thread-001",
        subject="Project proposal",
    )
    db.add(thread)
    db.flush()

    email = Email(
        email_account_id=account.id,
        thread_id=thread.id,
        gmail_message_id="test-message-001",
        sender="client@example.com",
        subject="Project proposal",
        body_text="Please review our project proposal.",
        received_at=datetime.now(timezone.utc),
        gmail_labels=["INBOX"],
    )
    db.add(email)
    db.commit()
    db.refresh(email)

    return email


def test_analyze_email_endpoint_success(api_client, monkeypatch):
    client, db = api_client
    email = create_test_email(db)

    analysis = EmailIntelligenceOutput(
        category=EmailCategory.CLIENT,
        sender_type=SenderType.CLIENT,
        department=Department.SALES,
        summary="Client requests a project proposal review.",
        key_points=["Review the proposal"],
        urgency=Urgency.HIGH,
        business_impact=BusinessImpact.MEDIUM,
        priority_reason="Client request requires timely attention.",
        action_items=[
            ActionItem(
                description="Review the project proposal",
                owner_role="Sales",
                deadline=None,
            )
        ],
        deadlines=[],
        entities=[],
        confidence=0.95,
    )

    fake_result = EmailIntelligenceResult(
        analysis=analysis,
        priority_score=70,
    )

    analyze_mock = Mock(return_value=fake_result)

    monkeypatch.setattr(
        "backend.services.email_processing_service.analyze_email",
        analyze_mock,
    )

    response = client.post(f"/emails/{email.id}/analyze")

    assert response.status_code == 200

    data = response.json()

    assert data["email_id"] == str(email.id)
    assert data["intelligence"]["category"] == "client"
    assert data["intelligence"]["urgency"] == "high"
    assert data["intelligence"]["priority_score"] == 70
    assert data["intelligence"]["summary"] == (
        "Client requests a project proposal review."
    )

    assert len(data["action_items"]) == 1
    assert data["action_items"][0]["description"] == (
        "Review the project proposal"
    )
    assert data["action_items"][0]["approval_status"] == "pending"

    assert analyze_mock.call_count == 1

def test_analyze_email_not_found(api_client):
    client, db = api_client

    import uuid

    response = client.post(f"/emails/{uuid.uuid4()}/analyze")

    assert response.status_code == 404
    assert response.json()["detail"] == "Email not found."


def test_analyze_email_groq_failure(api_client, monkeypatch):
    client, db = api_client
    email = create_test_email(db)

    from groq import APIError

    monkeypatch.setattr(
        "backend.services.email_processing_service.analyze_email",
        Mock(side_effect=APIError(
            message="Simulated provider failure",
            request=Mock(),
            body=None,
        )),
    )

    response = client.post(f"/emails/{email.id}/analyze")

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Email intelligence analysis failed."
    )


def test_analyze_email_validation_failure(api_client, monkeypatch):
    client, db = api_client
    email = create_test_email(db)

    from pydantic import ValidationError

    monkeypatch.setattr(
        "backend.services.email_processing_service.analyze_email",
        Mock(side_effect=ValidationError.from_exception_data(
            "EmailIntelligenceOutput",
            [],
        )),
    )

    response = client.post(f"/emails/{email.id}/analyze")

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Email intelligence analysis failed."
    )


def test_analyze_empty_email_returns_422(api_client):
    client, db = api_client
    email = create_test_email(db)

    email.subject = None
    email.body_text = None
    db.commit()

    response = client.post(f"/emails/{email.id}/analyze")

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Email contains no subject or body to analyze."
    )

def test_analyze_email_database_failure_rolls_back(api_client, monkeypatch):
    from sqlalchemy import select
    from sqlalchemy.exc import SQLAlchemyError

    from backend.models.email_action import EmailAction
    from backend.models.email_intelligence import EmailIntelligence

    from unittest.mock import Mock
    from backend.schemas import (
        ActionItem,
        BusinessImpact,
        Department,
        EmailCategory,
        EmailIntelligenceOutput,
        SenderType,
        Urgency,
    )
    from backend.services.email_intelligence_service import EmailIntelligenceResult

    client, db = api_client
    email = create_test_email(db)

    analysis = EmailIntelligenceOutput(
        category=EmailCategory.CLIENT,
        sender_type=SenderType.CLIENT,
        department=Department.SALES,
        summary="Database rollback test.",
        key_points=[],
        urgency=Urgency.HIGH,
        business_impact=BusinessImpact.MEDIUM,
        priority_reason="Testing persistence rollback.",
        action_items=[],
        deadlines=[],
        entities=[],
        confidence=0.95,
    )

    monkeypatch.setattr(
        "backend.services.email_processing_service.analyze_email",
        Mock(return_value=EmailIntelligenceResult(
            analysis=analysis,
            priority_score=70,
        )),
    )

    def simulate_partial_persistence_failure(session, email_id, result):
        session.add(
            EmailIntelligence(
                email_id=email_id,
                category="client",
                sender_type="client",
                department="sales",
                summary="Partial record that must be rolled back.",
                key_points=[],
                urgency="high",
                business_impact="medium",
                priority_reason="Simulated database failure.",
                priority_score=70,
                deadlines=[],
                entities=[],
                confidence=0.95,
            )
        )

        session.flush()

        raise SQLAlchemyError("Simulated database failure")

    monkeypatch.setattr(
        "backend.services.email_processing_service.persist_email_intelligence",
        simulate_partial_persistence_failure,
    )

    response = client.post(f"/emails/{email.id}/analyze")

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Could not save email intelligence."
    )

    intelligence = db.execute(
        select(EmailIntelligence).where(
            EmailIntelligence.email_id == email.id
        )
    ).scalar_one_or_none()

    actions = db.execute(
        select(EmailAction).where(
            EmailAction.email_id == email.id
        )
    ).scalars().all()

    assert intelligence is None
    assert actions == []

def test_get_email_intelligence_success(api_client, monkeypatch):
    client, db = api_client
    email = create_test_email(db)

    analysis = EmailIntelligenceOutput(
        category=EmailCategory.CLIENT,
        sender_type=SenderType.CLIENT,
        department=Department.SALES,
        summary="Client requests a proposal review.",
        key_points=["Review proposal"],
        urgency=Urgency.HIGH,
        business_impact=BusinessImpact.MEDIUM,
        priority_reason="Client request requires attention.",
        action_items=[
            ActionItem(
                description="Review proposal",
                owner_role="Sales",
                deadline=None,
            )
        ],
        deadlines=[],
        entities=[],
        confidence=0.95,
    )

    monkeypatch.setattr(
        "backend.services.email_processing_service.analyze_email",
        Mock(
            return_value=EmailIntelligenceResult(
                analysis=analysis,
                priority_score=70,
            )
        ),
    )

    analyze_response = client.post(
        f"/emails/{email.id}/analyze"
    )
    assert analyze_response.status_code == 200

    response = client.get(
        f"/emails/{email.id}/intelligence"
    )

    assert response.status_code == 200
    assert response.json()["intelligence"]["category"] == "client"
    assert response.json()["intelligence"]["priority_score"] == 70
    assert len(response.json()["action_items"]) == 1


def test_get_email_intelligence_not_yet_analyzed(api_client):
    client, db = api_client
    email = create_test_email(db)

    response = client.get(
        f"/emails/{email.id}/intelligence"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Email has not been analyzed."
    )


def test_get_email_intelligence_email_not_found(api_client):
    import uuid

    client, db = api_client

    response = client.get(
        f"/emails/{uuid.uuid4()}/intelligence"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Email not found."

def test_unexpected_analysis_failure_is_sanitized_and_rolled_back(
    api_client,
    monkeypatch,
    caplog,
):
    import logging

    from sqlalchemy import select

    from backend.models.email_intelligence import EmailIntelligence

    client, db = api_client
    email = create_test_email(db)

    def simulate_unexpected_failure(session, email_id):
        session.add(
            EmailIntelligence(
                email_id=email_id,
                category="client",
                sender_type="client",
                department="sales",
                summary="Partial record that must be rolled back.",
                key_points=[],
                urgency="high",
                business_impact="medium",
                priority_reason="Simulated failure.",
                priority_score=70,
                deadlines=[],
                entities=[],
                confidence=0.95,
            )
        )

        session.flush()

        raise LookupError("private diagnostic text")

    monkeypatch.setattr(
        "backend.api.routes.emails.process_email",
        simulate_unexpected_failure,
    )

    with caplog.at_level(logging.ERROR):
        response = client.post(
            f"/emails/{email.id}/analyze"
        )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Unexpected error while analyzing email."
    )

    intelligence = db.execute(
        select(EmailIntelligence).where(
            EmailIntelligence.email_id == email.id
        )
    ).scalar_one_or_none()

    assert intelligence is None

    assert str(email.id) in caplog.text
    assert "LookupError" in caplog.text
    assert "private diagnostic text" not in caplog.text

# --- Wingmate inbox, action queue, and Gmail sync API tests ---

def test_list_emails_excludes_deleted_messages(api_client):
    client, db = api_client
    email = create_test_email(db)

    deleted_email = Email(
        email_account_id=email.email_account_id,
        thread_id=email.thread_id,
        gmail_message_id="test-message-deleted",
        sender="other@example.com",
        subject="Deleted message",
        body_text="This message should not appear.",
        received_at=datetime.now(timezone.utc),
        gmail_labels=["INBOX"],
        is_deleted=True,
    )
    db.add(deleted_email)
    db.commit()

    response = client.get("/emails/")

    assert response.status_code == 200
    returned_ids = [item["id"] for item in response.json()]
    assert str(email.id) in returned_ids
    assert str(deleted_email.id) not in returned_ids


def test_list_emails_supports_account_filter_and_limit(api_client):
    client, db = api_client
    email = create_test_email(db)

    response = client.get(
        "/emails/",
        params={"account_id": str(email.email_account_id), "limit": 1},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == str(email.id)


def test_list_email_actions_filters_by_approval_status(api_client):
    from backend.models.email_action import EmailAction

    client, db = api_client
    email = create_test_email(db)

    pending_action = EmailAction(
        email_id=email.id,
        description="Review the proposal",
        original_description="Review the proposal",
        approval_status="pending",
    )
    approved_action = EmailAction(
        email_id=email.id,
        description="Send the approved proposal",
        original_description="Send the approved proposal",
        approval_status="approved",
    )
    db.add_all([pending_action, approved_action])
    db.commit()

    response = client.get(
        "/actions/",
        params={"approval_status": "pending"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == str(pending_action.id)
    assert response.json()[0]["approval_status"] == "pending"


def test_list_email_actions_rejects_invalid_status(api_client):
    client, db = api_client

    response = client.get(
        "/actions/",
        params={"approval_status": "archived"},
    )

    assert response.status_code == 422


def test_sync_email_account_calls_existing_sync_service(
    api_client,
    monkeypatch,
):
    client, db = api_client
    email = create_test_email(db)

    sync_mock = Mock(
        return_value={
            "account_id": str(email.email_account_id),
            "messages_found": 4,
            "messages_processed": 4,
            "messages_deleted": 0,
            "sync_type": "full",
            "history_id": "12345",
            "last_synced_at": "2026-12-22T10:00:00+00:00",
        }
    )

    monkeypatch.setattr(
        "backend.api.routes.accounts.sync_gmail_account",
        sync_mock,
    )

    response = client.post(
        f"/accounts/{email.email_account_id}/sync"
    )

    assert response.status_code == 200
    assert response.json()["messages_processed"] == 4
    sync_mock.assert_called_once()


def test_sync_email_account_not_found(api_client):
    import uuid

    client, db = api_client

    response = client.post(
        f"/accounts/{uuid.uuid4()}/sync"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Email account not found."


def test_reanalysis_adds_new_actions_without_overwriting_reviewed_actions(
    api_client,
    monkeypatch,
):
    from backend.models.email_action import EmailAction
    from backend.schemas import (
        ActionItem,
        BusinessImpact,
        Department,
        EmailCategory,
        EmailIntelligenceOutput,
        SenderType,
        Urgency,
    )
    from backend.services.email_intelligence_service import EmailIntelligenceResult

    client, db = api_client
    email = create_test_email(db)

    def make_result(action_descriptions):
        analysis = EmailIntelligenceOutput(
            category=EmailCategory.CLIENT,
            sender_type=SenderType.CLIENT,
            department=Department.SALES,
            summary="Updated analysis.",
            key_points=["Updated key point"],
            urgency=Urgency.LOW,
            business_impact=BusinessImpact.LOW,
            priority_reason="Reanalysis regression test.",
            action_items=[
                ActionItem(
                    description=description,
                    owner_role="recipient",
                    deadline=None,
                )
                for description in action_descriptions
            ],
            deadlines=[],
            entities=[],
            confidence=0.95,
        )

        return EmailIntelligenceResult(
            analysis=analysis,
            priority_score=20,
        )

    first_result = make_result([
        "Review the project proposal",
        "Check the project budget",
    ])

    second_result = make_result([
        "Review the project proposal",
        "Check the project budget",
        "Prepare the project timeline",
    ])

    analyze_mock = Mock(
        side_effect=[
            first_result,
            second_result,
            second_result,
        ]
    )

    monkeypatch.setattr(
        "backend.services.email_processing_service.analyze_email",
        analyze_mock,
    )

    # Initial analysis creates two actions.
    first_response = client.post(f"/emails/{email.id}/analyze")
    assert first_response.status_code == 200
    assert len(first_response.json()["action_items"]) == 2

    actions = db.query(EmailAction).filter(
        EmailAction.email_id == email.id
    ).order_by(EmailAction.created_at.asc()).all()

    assert len(actions) == 2

    edited_action = actions[0]
    edited_action.description = "Edited proposal review wording"
    edited_action.approval_status = "approved"

    rejected_action = actions[1]
    rejected_action.approval_status = "rejected"

    db.commit()

    edited_id = edited_action.id
    rejected_id = rejected_action.id

    # Reanalysis should add the genuinely new action only.
    second_response = client.post(f"/emails/{email.id}/analyze")
    assert second_response.status_code == 200

    refreshed = db.query(EmailAction).filter(
        EmailAction.email_id == email.id
    ).all()

    assert len(refreshed) == 3

    edited = db.get(EmailAction, edited_id)
    rejected = db.get(EmailAction, rejected_id)

    assert edited.description == "Edited proposal review wording"
    assert edited.original_description == "Review the project proposal"
    assert edited.approval_status == "approved"

    assert rejected.approval_status == "rejected"

    new_actions = [
        action for action in refreshed
        if action.description == "Prepare the project timeline"
    ]

    assert len(new_actions) == 1
    assert new_actions[0].approval_status == "pending"

    # Repeating the same analysis must not create another copy.
    third_response = client.post(f"/emails/{email.id}/analyze")
    assert third_response.status_code == 200

    final_actions = db.query(EmailAction).filter(
        EmailAction.email_id == email.id
    ).all()

    assert len(final_actions) == 3
    assert analyze_mock.call_count == 3
