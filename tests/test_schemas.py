import pytest
from pydantic import ValidationError

from app.core.schemas import TaskType, WritingTask


def test_revision_requires_original_text() -> None:
    with pytest.raises(ValidationError, match="original"):
        WritingTask(task_type=TaskType.REVISE, requirements="Improve this article")


def test_target_length_is_bounded() -> None:
    with pytest.raises(ValidationError):
        WritingTask(requirements="Write a report", target_length=10000)
