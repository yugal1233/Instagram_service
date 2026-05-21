"""Tests for the repository layer — pagination and GSI queries directly."""
import time


def _item(image_id, user_id, tag, uploaded_at):
    return {
        "image_id": image_id,
        "user_id": user_id,
        "filename": "a.jpg",
        "content_type": "image/jpeg",
        "tag": tag,
        "tags": {tag},
        "s3_key": f"{user_id}/{image_id}.jpg",
        "uploaded_at": uploaded_at,
        "status": "UPLOADED",
        "caption": "",
    }


def test_pagination_round_trip(aws):
    from src.lib import repository

    # Seed 5 images for the same user, with increasing timestamps
    base = int(time.time())
    for i in range(5):
        repository.put_pending(_item(f"id-{i}", "yugal", "t", f"2026-01-01T00:00:{i:02d}Z"))

    page1 = repository.list_by_user("yugal", limit=2)
    assert len(page1["items"]) == 2
    assert page1["next_token"] is not None

    page2 = repository.list_by_user("yugal", limit=2, next_token=page1["next_token"])
    assert len(page2["items"]) == 2
    assert page2["next_token"] is not None

    page3 = repository.list_by_user("yugal", limit=2, next_token=page2["next_token"])
    assert len(page3["items"]) == 1
    assert page3["next_token"] is None

    # No duplicates across pages
    seen = {i["image_id"] for i in page1["items"] + page2["items"] + page3["items"]}
    assert len(seen) == 5


def test_invalid_next_token_starts_from_beginning(aws):
    """A garbage token should be treated as 'no cursor' rather than crashing."""
    from src.lib import repository

    repository.put_pending(_item("id-1", "yugal", "t", "2026-01-01T00:00:00Z"))
    result = repository.list_by_user("yugal", limit=10, next_token="!!!not-base64!!!")
    assert len(result["items"]) == 1


def test_delete_returns_old_item(aws):
    from src.lib import repository

    repository.put_pending(_item("id-1", "yugal", "t", "2026-01-01T00:00:00Z"))
    deleted = repository.delete("id-1")
    assert deleted is not None
    assert deleted["image_id"] == "id-1"

    # Second delete returns None
    assert repository.delete("id-1") is None
