"""Managing tag categories and tags (the admin pages and scripts/seed_tags.py)."""

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.taxonomy.crud.tags import (
    delete_tag,
    delete_tag_category,
    insert_tag,
    insert_tag_category,
    select_tag_by_id,
    select_tag_by_title,
    select_tag_categories,
    select_tag_category_by_id,
    select_tag_category_by_name,
    select_tags,
    select_tags_by_category_id,
    select_tags_with_category,
    update_tag,
    update_tag_category,
)
from api.domains.taxonomy.types import TagCategoryItem, TagItem, TagWithCategoryItem
from api.platform.errors import ConflictError, NotFoundError


class TagCategoryNotFoundError(NotFoundError):
    def __init__(self, tag_category_id: str):
        self.tag_category_id = tag_category_id
        super().__init__(f"Unknown tag category id: {tag_category_id}")


class DuplicateTagCategoryNameError(ConflictError):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"Tag category name already exists: {name}")


class TagCategoryInUseError(ConflictError):
    def __init__(self, tag_category_id: str):
        self.tag_category_id = tag_category_id
        super().__init__(f"Tag category still has tags assigned: {tag_category_id}")


class TagNotFoundError(NotFoundError):
    def __init__(self, tag_id: str):
        self.tag_id = tag_id
        super().__init__(f"Unknown tag id: {tag_id}")


class DuplicateTagTitleError(ConflictError):
    def __init__(self, title: str):
        self.title = title
        super().__init__(f"Tag title already exists: {title}")


async def list_tag_categories(db: AsyncSession) -> list[TagCategoryItem]:
    return await select_tag_categories(db)


async def get_tag_category(tag_category_id: str, db: AsyncSession) -> TagCategoryItem:
    category = await select_tag_category_by_id(tag_category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(tag_category_id)
    return category


async def register_tag_category(name: str, db: AsyncSession) -> TagCategoryItem:
    existing = await select_tag_category_by_name(name, db)
    if existing is not None:
        raise DuplicateTagCategoryNameError(name)
    return await insert_tag_category(name, db)


async def modify_tag_category(
    tag_category_id: str, name: str, db: AsyncSession
) -> TagCategoryItem:
    category = await select_tag_category_by_id(tag_category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(tag_category_id)

    existing = await select_tag_category_by_name(name, db)
    if existing is not None and existing.id != tag_category_id:
        raise DuplicateTagCategoryNameError(name)

    return await update_tag_category(tag_category_id, name, db)


async def remove_tag_category(tag_category_id: str, db: AsyncSession) -> None:
    category = await select_tag_category_by_id(tag_category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(tag_category_id)

    tags_in_category = await select_tags_by_category_id(tag_category_id, db)
    if tags_in_category:
        raise TagCategoryInUseError(tag_category_id)

    await delete_tag_category(tag_category_id, db)


async def list_tags(db: AsyncSession) -> list[TagItem]:
    return await select_tags(db)


async def list_tags_with_category(db: AsyncSession) -> list[TagWithCategoryItem]:
    return await select_tags_with_category(db)


async def get_tag(tag_id: str, db: AsyncSession) -> TagItem:
    tag = await select_tag_by_id(tag_id, db)
    if tag is None:
        raise TagNotFoundError(tag_id)
    return tag


async def register_tag(title: str, category_id: str, db: AsyncSession) -> TagItem:
    category = await select_tag_category_by_id(category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(category_id)

    existing = await select_tag_by_title(title, db)
    if existing is not None:
        raise DuplicateTagTitleError(title)

    return await insert_tag(title, category_id, db)


async def modify_tag(
    tag_id: str, title: str, category_id: str, db: AsyncSession
) -> TagItem:
    tag = await select_tag_by_id(tag_id, db)
    if tag is None:
        raise TagNotFoundError(tag_id)

    category = await select_tag_category_by_id(category_id, db)
    if category is None:
        raise TagCategoryNotFoundError(category_id)

    existing = await select_tag_by_title(title, db)
    if existing is not None and existing.id != tag_id:
        raise DuplicateTagTitleError(title)

    return await update_tag(tag_id, title, category_id, db)


UnlinkTag = Callable[[str, AsyncSession], Awaitable[None]]
"""Removes every news-entry link to a tag without committing (news owns
`news_entry_tags`; taxonomy can't import news)."""


async def remove_tag(tag_id: str, db: AsyncSession, *, unlink_tag: UnlinkTag) -> None:
    """Deletes the tag. Its news-entry links go first through `unlink_tag`,
    since `news_entry_tags.tag_id` has no `ON DELETE`; `delete_tag`'s commit
    then covers both, so a failed delete leaves the links in place."""
    tag = await select_tag_by_id(tag_id, db)
    if tag is None:
        raise TagNotFoundError(tag_id)
    await unlink_tag(tag_id, db)
    await delete_tag(tag_id, db)


async def find_tag(tag_id: str, db: AsyncSession) -> TagItem | None:
    """The tag with this id, or None (unlike `get_tag`, which raises)."""
    return await select_tag_by_id(tag_id, db)
