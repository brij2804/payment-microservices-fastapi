"""Shared pagination parameters and helpers.

Every paginated list endpoint in the specs uses the same shape: ``page``
(default 1), ``page_size`` (default 20, max 100), and returns ``page``,
``page_size`` and ``total`` alongside the items.
"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Query

from .errors import bad_request

DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


@dataclass
class Page:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


def pagination_params(
    page: int = Query(DEFAULT_PAGE, ge=1, description="Page number, default 1."),
    page_size: int = Query(
        DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE,
        description="Results per page, default 20, max 100.",
    ),
) -> Page:
    return Page(page=page, page_size=page_size)
