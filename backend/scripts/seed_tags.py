"""Seed the database with the initial set of tag categories and tags."""

import asyncio
import json
import logging
from pathlib import Path

from api.domains.taxonomy.service.tags import (
    list_tag_categories,
    list_tags,
    register_tag,
    register_tag_category,
)
from api.platform.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TAG_CATEGORIES_FILE = Path(__file__).parent / "data" / "tags.json"


def load_tag_categories() -> list[dict]:
    with TAG_CATEGORIES_FILE.open() as f:
        return json.load(f)


async def seed_tags() -> None:
    tag_categories = load_tag_categories()

    async with SessionLocal() as db:
        existing_categories = await list_tag_categories(db)
        category_ids_by_name = {
            category.name: category.id for category in existing_categories
        }

        existing_tags = await list_tags(db)
        existing_tag_titles = {tag.title for tag in existing_tags}

        for category_data in tag_categories:
            category_name = category_data["name"]
            category_id = category_ids_by_name.get(category_name)
            if category_id is None:
                category = await register_tag_category(category_name, db)
                category_id = category.id
                category_ids_by_name[category_name] = category_id
                logger.info("Created tag category: %s", category_name)
            else:
                logger.info("Skipping existing tag category: %s", category_name)

            for tag_title in category_data["tags"]:
                if tag_title in existing_tag_titles:
                    logger.info("Skipping existing tag: %s", tag_title)
                    continue
                await register_tag(tag_title, category_id, db)
                existing_tag_titles.add(tag_title)
                logger.info("Created tag: %s", tag_title)


def main() -> None:
    asyncio.run(seed_tags())


if __name__ == "__main__":
    main()
