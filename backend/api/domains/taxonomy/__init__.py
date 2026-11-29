"""Taxonomy: the vocabulary articles are described with -- tag categories,
tags, entities and regions (with alliance memberships).

Owned tables (only this domain writes them): `tag_categories`, `tags`,
`entities`, `regions`, `alliance_memberships`.

Taxonomy is the lowest domain: it imports only `api.platform`. The link tables
between news entries and these terms (`news_entry_tags`, `news_entry_entities`,
`news_entry_regions`) belong to news, and user preferences over them belong to
users. When removing a tag needs its news links gone, the caller passes that
step in (`remove_tag(..., unlink_tag=...)`).

Import from here or from `api.domains.taxonomy.types`, never from `.service`
or `.crud`.
"""

from api.domains.taxonomy.service.entities import ensure_entities, entity_exists
from api.domains.taxonomy.service.regions import (
    DuplicateRegionNameError,
    RegionParentNotFoundError,
    list_regions,
    register_alliance_members,
    register_region,
)
from api.domains.taxonomy.service.tags import (
    DuplicateTagCategoryNameError,
    DuplicateTagTitleError,
    TagCategoryInUseError,
    TagCategoryNotFoundError,
    TagNotFoundError,
    UnlinkTag,
    get_tag,
    get_tag_category,
    list_tag_categories,
    list_tags,
    list_tags_with_category,
    modify_tag,
    modify_tag_category,
    register_tag,
    register_tag_category,
    remove_tag,
    remove_tag_category,
)
from api.domains.taxonomy.types import (
    EntityItem,
    RegionItem,
    TagCategoryItem,
    TagItem,
    TagWithCategoryItem,
)

__all__ = [
    "DuplicateRegionNameError",
    "DuplicateTagCategoryNameError",
    "DuplicateTagTitleError",
    "EntityItem",
    "RegionItem",
    "RegionParentNotFoundError",
    "TagCategoryInUseError",
    "TagCategoryItem",
    "TagCategoryNotFoundError",
    "TagItem",
    "TagNotFoundError",
    "TagWithCategoryItem",
    "UnlinkTag",
    "ensure_entities",
    "entity_exists",
    "get_tag",
    "get_tag_category",
    "list_regions",
    "list_tag_categories",
    "list_tags",
    "list_tags_with_category",
    "modify_tag",
    "modify_tag_category",
    "register_alliance_members",
    "register_region",
    "register_tag",
    "register_tag_category",
    "remove_tag",
    "remove_tag_category",
]
