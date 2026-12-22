from backend.services.gmail_sync import extract_history_changes


def test_extract_history_changes():

    history_records = [
        {
            "messagesAdded": [
                {"message": {"id": "message-A"}}
            ],
            "messagesDeleted": [
                {"message": {"id": "message-B"}}
            ],
            "labelsAdded": [
                {
                    "message": {"id": "message-C"},
                    "labelIds": ["STARRED", "IMPORTANT"],
                }
            ],
            "labelsRemoved": [
                {
                    "message": {"id": "message-D"},
                    "labelIds": ["INBOX"],
                }
            ],
        },
        {
            "messagesAdded": [
                {"message": {"id": "message-A"}}
            ],
            "labelsAdded": [
                {
                    "message": {"id": "message-C"},
                    "labelIds": ["CATEGORY_PERSONAL"],
                }
            ],
        },
    ]

    changes = extract_history_changes(history_records)

    assert changes["added"] == {"message-A"}
    assert changes["deleted"] == {"message-B"}

    assert changes["labels_added"] == {
        "message-C": {
            "STARRED",
            "IMPORTANT",
            "CATEGORY_PERSONAL",
        }
    }

    assert changes["labels_removed"] == {
        "message-D": {"INBOX"}
    }

    print("GMAIL HISTORY EXTRACTION TEST PASSED!")


def test_empty_history():

    changes = extract_history_changes([])

    assert changes == {
        "added": set(),
        "deleted": set(),
        "labels_added": {},
        "labels_removed": {},
    }

    print("EMPTY HISTORY TEST PASSED!")
