"""Bounded human review transport, separate from durable mutation receipts."""

import hashlib
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.models import StrictFrozenModel
from .authorization import PackageReview


class ReviewRequest(StrictFrozenModel):
    package_id: str = Field(pattern=r"^[a-z][a-z0-9]*(?:[-_.][a-z0-9]+)*$", max_length=128)
    package_version: str = Field(pattern=r"^\d+\.\d+\.\d+$", max_length=32)
    expected_package_revision: int = Field(ge=1, le=(1 << 53) - 1)


class ReviewResponse(StrictFrozenModel):
    version: Literal[1] = 1
    command: Literal["review"] = "review"
    instance_id: str
    request: ReviewRequest
    status: Literal["ok", "error"]
    code: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    message: str = Field(max_length=512)
    review: PackageReview | None = None
    review_sha256: str | None = None
    backend_source: str | None = None

    @model_validator(mode="after")
    def consistent(self):
        if str(UUID(self.instance_id)) != self.instance_id:
            raise ValueError("Noncanonical instance identity")
        if self.status == "error":
            if any(value is not None for value in (self.review, self.review_sha256, self.backend_source)):
                raise ValueError("Errors cannot carry partial review material")
        else:
            if self.code != "review-ready" or self.review is None or self.backend_source is None:
                raise ValueError("Incomplete review")
            if (self.review.package_id, self.review.package_version, self.review.package_revision) != (
                    self.request.package_id, self.request.package_version, self.request.expected_package_revision):
                raise ValueError("Review identity mismatch")
            if canonical_sha256(self.review).value != self.review_sha256:
                raise ValueError("Review digest mismatch")
            if hashlib.sha256(self.backend_source.encode("utf-8")).hexdigest() != self.review.backend_sha256:
                raise ValueError("Backend digest mismatch")
        return self
