import pytest

from utils.json_utils import extract_json


def test_plain_json():
    assert extract_json('[{"a": 1}]') == [{"a": 1}]


def test_markdown_fence():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_prose_around_json():
    assert extract_json('Sure! Here it is:\n[1, 2, 3]\nHope it helps') == [1, 2, 3]


@pytest.mark.parametrize("bad", ["", "no json here", "{broken", None])
def test_invalid_raises_value_error(bad):
    with pytest.raises(ValueError):
        extract_json(bad)
