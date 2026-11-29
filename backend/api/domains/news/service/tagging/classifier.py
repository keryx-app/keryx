"""The LLM classifier: prompt, structured output types and the pydantic-ai
agent that tags a batch of article titles with one tag, entities and
regions (`classify_titles`). `pipeline.py` drives it."""

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider

from api.domains.news.types import NewsEntryItem
from api.domains.taxonomy.types import RegionItem, TagItem
from api.platform.settings import get_anthropic_settings
from infrastructure.models.news import RegionRole

MODEL_NAME = "claude-haiku-4-5"


MAX_ENTITIES_PER_ARTICLE = 5


MAX_REGIONS_PER_ARTICLE = 5


_CONTENT_TRUNCATION_CHARS = 1500


_SYSTEM_PROMPT = (
    "You are a news classification assistant. You will be given a list of "
    "predefined tags and a numbered list of articles, each with a title and, "
    "when available, an excerpt of the article's body text beneath it. Use "
    "the excerpt as additional context when present, but every article has "
    "at least a title. For each article, "
    "choose the single tag that best matches its subject. If none of the tags "
    "are a confident match, return null for that article. Never return a tag "
    "that isn't in the provided list.\n\n"
    "Some articles are not news stories and must be rejected: quizzes, "
    "polls that ask readers to vote, and live coverage (live blogs, live "
    "scores, minute-by-minute or as-it-happens updates). For those, set "
    '"rejected" to true and return a null tag, no entities and no regions. '
    "Judge the format, not the topic: a report on a finished match, an "
    "article about opinion poll results, or a regular story about an event "
    'is still news. Set "rejected" to false for every article that is not '
    "a quiz, a reader poll or live coverage.\n\n"
    "For each article also extract the entities it is about: people, "
    "organizations, places, events, and competitions. Include an entity when "
    "it is strongly implied even if it is not named in the title -- for "
    "example, an article about a Formula 1 driver implies the entity "
    '"Formula 1", and an article about Greenland and Denmark\'s shared '
    'history implies "Denmark".\n\n'
    "Always return each entity by its full, canonical name so the same "
    "real-world thing is always written identically across articles:\n"
    '- Expand short forms and abbreviations: "Man United" -> "Manchester '
    'United", "Italian GP" -> "Italian Grand Prix".\n'
    '- Complete partial names to the full name: "Baleba" -> "Carlos Baleba", '
    '"Antonelli" -> "Kimi Antonelli".\n'
    "- Use the official name for organizations and places.\n"
    'When the article refers to something in the provided "Known entities" '
    "list, reuse that exact spelling. Return at most 5 entities per article, "
    "and an empty list when there are none.\n\n"
    "For each article also identify up to 5 regions it concerns, chosen only "
    "from the provided region catalog of countries and alliances. Each "
    "region is judged on its own; none implies another:\n"
    "- Tag every country the story is about, not just one.\n"
    "- Tag an alliance (such as the EU or NATO) only when the alliance itself "
    "acts or is the subject -- its institutions, summits, decisions or "
    "operations. Never tag an alliance just because one of its member "
    'countries appears: a story about a French election gets "France", not '
    '"EU" or "NATO".\n'
    "- A story about a whole part of the world (e.g. a heatwave across "
    "southern Europe) gets the countries it names, or no regions if it names "
    "none.\n"
    'For each region, also classify its role: "subject" when the article is '
    'centrally about that region, "involved" when the region is an active '
    'participant but not the focus, and "mentioned" when it is only '
    "incidental context. Return an empty list when no region applies, "
    "including stories with no regional angle at all.\n\n"
    "Examples:\n"
    '- "How Antonelli\'s penalty will affect Italian GP markets" (Motorsport) '
    '-> entities ["Kimi Antonelli", "Italian Grand Prix", "Formula 1"]\n'
    '- "Man United complete $89M signing of Baleba" (Football) -> entities '
    '["Manchester United", "Carlos Baleba"]\n'
    '- "Greenland to open truth commission over forced contraception of Inuit '
    'women scheme" (Politics) -> entities ["Greenland", "Denmark", '
    '"Inuit"], regions "Greenland" (subject), "Denmark" (involved)\n'
    '- "France raises retirement age amid union protests" (Politics) -> '
    'region "France" (subject), not "EU"\n'
    '- "EU fines Apple over Irish tax deal" (Business) -> regions "EU" '
    '(subject), "Ireland" (involved)\n'
    '- "Germany and France sign defence pact" (Politics) -> regions '
    '"Germany" (subject), "France" (subject), not "EU" or "NATO"\n'
    '- "NATO leaders meet in Vilnius" (Politics) -> regions "NATO" '
    '(subject), "Lithuania" (mentioned)\n'
    '- "Scientists discover new exoplanet 400 light-years away" (Science) -> '
    "no regions\n"
    '- "Quiz: How well do you know this week\'s news?" -> rejected\n'
    '- "Live: Arsenal v Chelsea - Premier League updates" -> rejected\n'
    '- "Poll: Who should be the next England manager? Vote now" -> rejected\n'
    '- "Arsenal beat Chelsea 2-1 to go top of the league" (Football) -> '
    "not rejected\n"
    '- "New poll shows support for the government falling" (Politics) -> '
    "not rejected"
)


class RegionTag(BaseModel):
    name: str
    role: RegionRole


class ArticleTag(BaseModel):
    index: int
    tag: str | None
    entities: list[str] = []
    regions: list[RegionTag] = []
    rejected: bool = False


class ClassificationResult(BaseModel):
    articles: list[ArticleTag]


@lru_cache
def _get_agent() -> Agent:
    settings = get_anthropic_settings()
    model = AnthropicModel(
        MODEL_NAME,
        provider=AnthropicProvider(api_key=settings.anthropic_api_key),
    )
    return Agent(model=model, system_prompt=_SYSTEM_PROMPT)


def _build_output_type(
    tag_titles: list[str], region_names: list[str]
) -> type[BaseModel]:
    """Builds a response model whose `tag` field is a `Literal` over the
    current tag titles (so the LLM can only return one of those titles, or
    null) and whose `regions[].name` field is a `Literal` over the current
    region catalog names -- same technique, for the same reason: there's no
    separate validation step to reject a hallucinated tag or region, because
    the model can't structurally produce one.

    When `region_names` is empty (e.g. the region catalog hasn't been seeded
    in this environment), the region-name Literal falls back to a single
    sentinel value that never appears in the prompt's catalog listing, so
    the LLM has nothing valid to return and every article's `regions` stays
    empty -- the rest of classification is unaffected.
    """

    tag_literal = Literal[tuple(tag_titles)]
    region_literal = (
        Literal[tuple(region_names)]
        if region_names
        else Literal["__no_regions_seeded__"]
    )

    class ConstrainedRegionTag(BaseModel):
        name: region_literal
        role: RegionRole

    class ConstrainedArticleTag(BaseModel):
        index: int
        tag: tag_literal | None = None
        entities: list[str] = []
        regions: list[ConstrainedRegionTag] = []
        rejected: bool = False

    class ConstrainedClassificationResult(BaseModel):
        articles: list[ConstrainedArticleTag]

    return ConstrainedClassificationResult


def _format_article_line(index: int, entry: NewsEntryItem) -> str:
    line = f"{index}. {entry.title}"
    if entry.content:
        line = f"{line}\n{entry.content[:_CONTENT_TRUNCATION_CHARS]}"
    return line


def _build_region_catalog_lines(regions: list[RegionItem]) -> str:
    """One line per region with its kind, e.g. "- France (country)" or
    "- EU (alliance)" -- the kind is what tells the LLM which rule applies.
    No hierarchy context: tags are independent of each other (KER-149)."""
    return "\n".join(f"- {region.name} ({region.kind})" for region in regions)


def _build_prompt(
    entries: list[NewsEntryItem],
    tags: list[TagItem],
    category_name_by_id: dict[str, str],
    known_entities: list[str],
    regions: list[RegionItem],
) -> str:
    tag_lines = "\n".join(
        f"- {tag.title} (category: {category_name_by_id[tag.category_id]})"
        for tag in tags
    )
    article_lines = "\n".join(
        _format_article_line(index, entry) for index, entry in enumerate(entries)
    )
    blocks = [f"Tags:\n{tag_lines}"]
    if regions:
        blocks.append(f"Regions:\n{_build_region_catalog_lines(regions)}")
    if known_entities:
        known_lines = "\n".join(f"- {name}" for name in known_entities)
        blocks.insert(0, f"Known entities:\n{known_lines}")
    blocks.append(f"Articles:\n{article_lines}")
    return "\n\n".join(blocks)


async def classify_titles(
    entries: list[NewsEntryItem],
    tags: list[TagItem],
    category_name_by_id: dict[str, str],
    known_entities: list[str],
    regions: list[RegionItem],
) -> ClassificationResult:
    """Calls Claude once to classify every entry's title against `tags`,
    extract the entities each title is about, tag up to 5 regions (each
    with a role) chosen from `regions`, and flag quizzes, reader polls and
    live coverage as rejected (KER-100).

    Kept separate from `classify_and_tag_news_entries` so that function's
    unit tests can mock this one function rather than the LLM call itself --
    exercising this function for real means calling the live Anthropic API,
    which unit tests must never do.
    """
    output_type = _build_output_type(
        [tag.title for tag in tags], [region.name for region in regions]
    )
    prompt = _build_prompt(entries, tags, category_name_by_id, known_entities, regions)
    agent_result = await _get_agent().run(prompt, output_type=output_type)
    return ClassificationResult(
        articles=[article.model_dump() for article in agent_result.output.articles]
    )
