from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
from uuid import uuid4

import pytest
from googleapiclient.errors import HttpError

import backend.services.gmail_sync as sync


def make_db(history_id=None):
    account = SimpleNamespace(
        history_id=history_id,
        last_synced_at=None,
    )

    db = MagicMock()
    db.get.return_value = account

    return db, account


def test_initial_full_sync():
    db, account = make_db(history_id=None)
    account_id = uuid4()

    full_result = {
        "messages_found": 10,
        "messages_processed": 10,
        "messages_deleted": 0,
        "latest_history_id": "200",
        "sync_type": "full",
    }

    with (
        patch.object(sync, "build_gmail_client"),
        patch.object(
            sync,
            "perform_full_gmail_sync",
            return_value=full_result,
        ) as full_mock,
    ):
        result = sync.sync_gmail_account(db, account_id)

    full_mock.assert_called_once()

    assert account.history_id == "200"
    assert account.last_synced_at is not None
    assert result["sync_type"] == "full"
    assert result["history_id"] == "200"


def test_incremental_sync():
    db, account = make_db(history_id="100")
    account_id = uuid4()

    history_result = {
        "history_records": [{"id": "record-1"}],
        "latest_history_id": "150",
    }

    changes = {
        "added": {"message-1"},
        "deleted": set(),
        "labels_added": {},
        "labels_removed": {},
    }

    with (
        patch.object(sync, "build_gmail_client"),
        patch.object(
            sync,
            "list_gmail_history",
            return_value=history_result,
        ),
        patch.object(
            sync,
            "extract_history_changes",
            return_value=changes,
        ),
        patch.object(
            sync,
            "process_gmail_history_changes",
            return_value={
                "messages_processed": 1,
                "messages_deleted": 0,
            },
        ),
    ):
        result = sync.sync_gmail_account(db, account_id)

    assert account.history_id == "150"
    assert result["sync_type"] == "incremental"
    assert result["messages_processed"] == 1


def test_empty_incremental_sync():
    db, account = make_db(history_id="100")
    account_id = uuid4()

    with (
        patch.object(sync, "build_gmail_client"),
        patch.object(
            sync,
            "list_gmail_history",
            return_value={
                "history_records": [],
                "latest_history_id": "110",
            },
        ),
        patch.object(
            sync,
            "extract_history_changes",
            return_value={
                "added": set(),
                "deleted": set(),
                "labels_added": {},
                "labels_removed": {},
            },
        ),
        patch.object(
            sync,
            "process_gmail_history_changes",
            return_value={
                "messages_processed": 0,
                "messages_deleted": 0,
            },
        ) as process_mock,
    ):
        result = sync.sync_gmail_account(db, account_id)

    assert result["messages_processed"] == 0
    assert result["messages_deleted"] == 0
    assert account.history_id == "110"
    process_mock.assert_called_once()


def test_expired_cursor_triggers_full_recovery():
    db, account = make_db(history_id="old-cursor")
    account_id = uuid4()

    expired_error = HttpError(
        resp=SimpleNamespace(
            status=404,
            reason="Not Found",
        ),
        content=b"History cursor expired",
    )

    full_result = {
        "messages_found": 20,
        "messages_processed": 20,
        "messages_deleted": 2,
        "latest_history_id": "300",
        "sync_type": "full",
    }

    with (
        patch.object(sync, "build_gmail_client"),
        patch.object(
            sync,
            "list_gmail_history",
            side_effect=expired_error,
        ),
        patch.object(
            sync,
            "perform_full_gmail_sync",
            return_value=full_result,
        ) as recovery_mock,
    ):
        result = sync.sync_gmail_account(db, account_id)

    recovery_mock.assert_called_once()

    assert result["sync_type"] == "full"
    assert account.history_id == "300"
    assert result["messages_deleted"] == 2


def test_non_404_gmail_error_does_not_trigger_recovery():
    db, account = make_db(history_id="100")
    account_id = uuid4()

    api_error = HttpError(
        resp=SimpleNamespace(
            status=500,
            reason="Internal Server Error",
        ),
        content=b"Gmail API failure",
    )

    with (
        patch.object(sync, "build_gmail_client"),
        patch.object(
            sync,
            "list_gmail_history",
            side_effect=api_error,
        ),
        patch.object(
            sync,
            "perform_full_gmail_sync",
        ) as recovery_mock,
    ):
        with pytest.raises(HttpError):
            sync.sync_gmail_account(db, account_id)

    recovery_mock.assert_not_called()
    assert account.history_id == "100"
    db.rollback.assert_called_once()


def test_processing_failure_preserves_history_cursor():
    db, account = make_db(history_id="100")
    account_id = uuid4()

    with (
        patch.object(sync, "build_gmail_client"),
        patch.object(
            sync,
            "list_gmail_history",
            return_value={
                "history_records": [{"id": "record-1"}],
                "latest_history_id": "200",
            },
        ),
        patch.object(
            sync,
            "extract_history_changes",
            return_value={
                "added": {"message-1"},
                "deleted": set(),
                "labels_added": {},
                "labels_removed": {},
            },
        ),
        patch.object(
            sync,
            "process_gmail_history_changes",
            side_effect=RuntimeError("Message processing failed"),
        ),
    ):
        with pytest.raises(RuntimeError):
            sync.sync_gmail_account(db, account_id)

    assert account.history_id == "100"
    db.rollback.assert_called_once()


def test_full_sync_bootstrap_processes_changes_after_mailbox_scan():
    db = SimpleNamespace()
    account_id = uuid4()
    gmail = object()

    changes = {
        "added": {"new-message"},
        "deleted": set(),
        "labels_added": {},
        "labels_removed": {},
    }

    with (
        patch.object(
            sync,
            "get_gmail_history_id",
            return_value="100",
        ) as cursor_mock,
        patch.object(
            sync,
            "list_gmail_messages",
            return_value=[{"id": "existing-message"}],
        ) as list_mock,
        patch.object(
            sync,
            "fetch_gmail_message",
            return_value={"id": "existing-message"},
        ),
        patch.object(
            sync,
            "parse_gmail_message",
            return_value={"message_id": "existing-message"},
        ),
        patch.object(sync, "ingest_email") as ingest_mock,
        patch.object(
            sync,
            "reconcile_gmail_mailbox",
            return_value=0,
        ) as reconcile_mock,
        patch.object(
            sync,
            "list_gmail_history",
            return_value={
                "history_records": [{"id": "record-1"}],
                "latest_history_id": "200",
            },
        ) as history_mock,
        patch.object(
            sync,
            "extract_history_changes",
            return_value=changes,
        ),
        patch.object(
            sync,
            "process_gmail_history_changes",
            return_value={
                "messages_processed": 1,
                "messages_deleted": 0,
            },
        ) as process_mock,
    ):
        result = sync.perform_full_gmail_sync(
            db=db,
            account_id=account_id,
            gmail=gmail,
        )

    cursor_mock.assert_called_once_with(gmail)
    list_mock.assert_called_once_with(
        gmail=gmail,
        max_messages=None,
        query="newer_than:90d",
    )
    ingest_mock.assert_called_once()
    reconcile_mock.assert_not_called()
    history_mock.assert_called_once_with(
        gmail=gmail,
        start_history_id="100",
    )
    process_mock.assert_called_once()

    assert result["messages_processed"] == 2
    assert result["latest_history_id"] == "200"
    assert result["sync_type"] == "full"


def test_mailbox_reconciliation_marks_missing_messages_deleted():
    missing_email = SimpleNamespace(
        gmail_message_id="missing-message",
        is_deleted=False,
        deleted_at=None,
    )

    existing_email = SimpleNamespace(
        gmail_message_id="existing-message",
        is_deleted=False,
        deleted_at=None,
    )

    db = MagicMock()
    db.scalars.return_value.all.return_value = [
        missing_email,
        existing_email,
    ]

    deleted_count = sync.reconcile_gmail_mailbox(
        db=db,
        account_id=uuid4(),
        remote_message_ids={"existing-message"},
    )

    assert deleted_count == 1
    assert missing_email.is_deleted is True
    assert missing_email.deleted_at is not None

    assert existing_email.is_deleted is False
    db.commit.assert_called_once()


def test_list_gmail_messages_forwards_query_across_pages():
    gmail = MagicMock()

    list_mock = (
        gmail.users.return_value
        .messages.return_value
        .list
    )

    list_mock.return_value.execute.side_effect = [
        {
            "messages": [{"id": "message-1"}],
            "nextPageToken": "next-page",
        },
        {
            "messages": [{"id": "message-2"}],
        },
    ]

    result = sync.list_gmail_messages(
        gmail=gmail,
        max_messages=None,
        query="newer_than:90d",
    )

    assert result == [
        {"id": "message-1"},
        {"id": "message-2"},
    ]

    assert list_mock.call_count == 2

    first_call = list_mock.call_args_list[0].kwargs
    second_call = list_mock.call_args_list[1].kwargs

    assert first_call["q"] == "newer_than:90d"
    assert second_call["q"] == "newer_than:90d"
    assert second_call["pageToken"] == "next-page"


def test_full_sync_enforces_exact_90_day_cutoff():
    db = SimpleNamespace()
    account_id = uuid4()
    gmail = object()

    now = datetime.now(timezone.utc)

    recent_date = now - timedelta(days=10)
    old_date = now - timedelta(days=100)

    recent_ms = int(recent_date.timestamp() * 1000)
    old_ms = int(old_date.timestamp() * 1000)

    references = [
        {"id": "recent-message"},
        {"id": "old-message"},
    ]

    raw_messages = {
        "recent-message": {"id": "recent-message"},
        "old-message": {"id": "old-message"},
    }

    parsed_messages = {
        "recent-message": {
            "message_id": "recent-message",
            "internal_date": str(recent_ms),
        },
        "old-message": {
            "message_id": "old-message",
            "internal_date": str(old_ms),
        },
    }

    with (
        patch.object(
            sync,
            "get_gmail_history_id",
            return_value="100",
        ),
        patch.object(
            sync,
            "list_gmail_messages",
            return_value=references,
        ) as list_mock,
        patch.object(
            sync,
            "fetch_gmail_message",
            side_effect=lambda gmail, message_id: raw_messages[message_id],
        ),
        patch.object(
            sync,
            "parse_gmail_message",
            side_effect=lambda raw: parsed_messages[raw["id"]],
        ),
        patch.object(sync, "ingest_email") as ingest_mock,
        patch.object(
            sync,
            "reconcile_gmail_mailbox",
        ) as reconcile_mock,
        patch.object(
            sync,
            "list_gmail_history",
            return_value={
                "history_records": [],
                "latest_history_id": "200",
            },
        ),
        patch.object(
            sync,
            "extract_history_changes",
            return_value={
                "added": set(),
                "deleted": set(),
                "labels_added": {},
                "labels_removed": {},
            },
        ),
        patch.object(
            sync,
            "process_gmail_history_changes",
            return_value={
                "messages_processed": 0,
                "messages_deleted": 0,
            },
        ),
    ):
        result = sync.perform_full_gmail_sync(
            db=db,
            account_id=account_id,
            gmail=gmail,
        )

    list_mock.assert_called_once_with(
        gmail=gmail,
        max_messages=None,
        query="newer_than:90d",
    )

    # Only the recent message enters local storage and the job queue.
    ingest_mock.assert_called_once_with(
        db=db,
        account_id=account_id,
        parsed_email=parsed_messages["recent-message"],
        analysis_priority=10,
    )

    # Initial import must never infer deletion from a partial mailbox scan.
    reconcile_mock.assert_not_called()

    assert result["messages_found"] == 1
    assert result["messages_processed"] == 1
    assert result["messages_deleted"] == 0
    assert result["latest_history_id"] == "200"
