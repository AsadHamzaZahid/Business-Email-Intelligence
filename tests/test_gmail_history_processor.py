from unittest.mock import patch

from backend.services.gmail_sync import process_gmail_history_changes


def test_process_gmail_history_changes():

    changes = {
        "added": {"new-1", "shared-1"},
        "deleted": {"deleted-1"},
        "labels_added": {
            "shared-1": {"STARRED"},
            "label-1": {"IMPORTANT"},
        },
        "labels_removed": {
            "label-2": {"INBOX"},
            "deleted-1": {"INBOX"},
        },
    }

    fake_message = {"id": "fake-message"}
    parsed_message = {"message_id": "parsed-message"}

    with (
        patch(
            "backend.services.gmail_sync.fetch_gmail_message",
            return_value=fake_message,
        ) as fetch_mock,
        patch(
            "backend.services.gmail_sync.parse_gmail_message",
            return_value=parsed_message,
        ) as parse_mock,
        patch(
            "backend.services.gmail_sync.ingest_email",
        ) as ingest_mock,
        patch(
            "backend.services.gmail_sync.mark_email_deleted",
            return_value=True,
        ) as delete_mock,
    ):

        result = process_gmail_history_changes(
            db=None,
            account_id="test-account",
            gmail=None,
            changes=changes,
        )

    # Four unique, non-deleted message IDs must be fetched.
    expected_message_ids = {
        "new-1",
        "shared-1",
        "label-1",
        "label-2",
    }

    fetched_message_ids = {
        call.kwargs["message_id"]
        for call in fetch_mock.call_args_list
    }

    assert fetched_message_ids == expected_message_ids
    assert fetch_mock.call_count == 4

    # Every fetched message must be parsed and ingested.
    assert parse_mock.call_count == 4

    for call in parse_mock.call_args_list:
        assert call.args == (fake_message,)

    assert ingest_mock.call_count == 4

    for call in ingest_mock.call_args_list:
        assert call.kwargs["db"] is None
        assert call.kwargs["account_id"] == "test-account"
        assert call.kwargs["parsed_email"] == parsed_message

    # Deleted messages must be marked without fetching.
    delete_mock.assert_called_once_with(
        db=None,
        account_id="test-account",
        gmail_message_id="deleted-1",
    )

    assert "deleted-1" not in fetched_message_ids

    assert result == {
        "messages_processed": 4,
        "messages_deleted": 1,
    }


def test_empty_history_processor():

    changes = {
        "added": set(),
        "deleted": set(),
        "labels_added": {},
        "labels_removed": {},
    }

    with (
        patch("backend.services.gmail_sync.fetch_gmail_message") as fetch_mock,
        patch("backend.services.gmail_sync.parse_gmail_message") as parse_mock,
        patch("backend.services.gmail_sync.ingest_email") as ingest_mock,
        patch("backend.services.gmail_sync.mark_email_deleted") as delete_mock,
    ):

        result = process_gmail_history_changes(
            db=None,
            account_id="test-account",
            gmail=None,
            changes=changes,
        )

    fetch_mock.assert_not_called()
    parse_mock.assert_not_called()
    ingest_mock.assert_not_called()
    delete_mock.assert_not_called()

    assert result == {
        "messages_processed": 0,
        "messages_deleted": 0,
    }
