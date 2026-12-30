"""Validated API request shapes. Fields intentionally mirror executable SQL schema."""

import re
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class PublicEntitySummary(BaseModel):
    id: int
    name: str


class PublicEventSummary(BaseModel):
    code: str
    title: str
    summary: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    date_text: str | None = None
    date_certainty: Literal["exact", "approximate", "unknown"] | None = None
    event_type: str | None = None
    location_text: str | None = None
    figures: list[PublicEntitySummary] = Field(default_factory=list)
    places: list[PublicEntitySummary] = Field(default_factory=list)


class PublicEventFigure(BaseModel):
    id: int
    name: str
    role_note: str | None = None


class PublicEventPlace(BaseModel):
    id: int
    name: str
    latitude: float | None = None
    longitude: float | None = None
    name_in_source: str | None = None


class PublicEventSource(BaseModel):
    id: int
    title: str
    authors: str | None = None
    publisher: str | None = None
    published_year: int | None = None
    printed_page: int | None = None
    file_page: int | None = None


class PublicEventTimeline(BaseModel):
    sequence_no: int
    time_text: str | None = None
    start_year: int | None = None
    start_month: int | None = None
    start_day: int | None = None
    end_year: int | None = None
    location: str | None = None
    details: str | None = None
    normalized_summary: str | None = None
    participants: object | None = None
    participant_roles: object | None = None
    key_actions: object | None = None
    forces: str | None = None
    stage_result: str | None = None
    printed_page: int | None = None
    file_page: int | None = None


class PublicEventDetail(BaseModel):
    code: str
    title: str
    summary: str | None = None
    content: str | None = None
    start_year: int | None = None
    start_month: int | None = None
    start_day: int | None = None
    end_year: int | None = None
    end_month: int | None = None
    end_day: int | None = None
    date_text: str | None = None
    date_certainty: Literal["exact", "approximate", "unknown"] | None = None
    event_type: str | None = None
    location_text: str | None = None
    context: str | None = None
    root_cause: str | None = None
    direct_cause: str | None = None
    objectives: str | None = None
    forces: str | None = None
    direct_result: str | None = None
    long_term_impact: str | None = None
    historical_significance: str | None = None
    historical_lessons: str | None = None
    period_text: str | None = None
    figures: list[PublicEventFigure] = Field(default_factory=list)
    places: list[PublicEventPlace] = Field(default_factory=list)
    dynasties: list[PublicEntitySummary] = Field(default_factory=list)
    sources: list[PublicEventSource] = Field(default_factory=list)
    timeline: list[PublicEventTimeline] = Field(default_factory=list)


class QuizOptionPublic(BaseModel):
    id: int
    text: str


class QuizQuestionPublic(BaseModel):
    id: int
    prompt: str
    options: list[QuizOptionPublic]
    citations: list[PublicEventSource] = Field(default_factory=list)


class QuizSummary(BaseModel):
    id: int
    title: str
    difficulty: str | None = None
    topic: str | None = None
    status: Literal["published"] = "published"


class QuizDetail(QuizSummary):
    questions: list[QuizQuestionPublic] = Field(default_factory=list)


class QuizSubmitAnswer(StrictModel):
    question_id: int = Field(gt=0)
    option_id: int = Field(gt=0)


class QuizSubmitRequest(StrictModel):
    quiz_id: int = Field(gt=0)
    answers: list[QuizSubmitAnswer] = Field(min_length=1)


class QuizSubmitResult(BaseModel):
    quiz_id: int
    correct: int
    total: int
    score_percent: float


class QuizAttemptSubmitAnswer(StrictModel):
    question_id: int = Field(gt=0)
    option_ids: list[int] = Field(min_length=1)


class QuizAttemptSubmitRequest(StrictModel):
    attempt_token: str = Field(min_length=32, max_length=256)
    answers: list[QuizAttemptSubmitAnswer]


class QuizAttemptStartResult(BaseModel):
    attempt_id: int
    attempt_token: str
    quiz_version_id: int
    deadline_at: object | None = None


class QuizAttemptResultRequest(StrictModel):
    attempt_token: str = Field(min_length=32, max_length=256)


class QuizCreateAdmin(StrictModel):
    code: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    topic: str | None = Field(default=None, max_length=100)
    difficulty: Literal["easy", "medium", "hard"] = "medium"


class QuizOptionCreate(StrictModel):
    text: str = Field(min_length=1)
    is_correct: bool


class QuizQuestionCreate(StrictModel):
    prompt: str = Field(min_length=1)
    explanation: str | None = None
    topic: str | None = Field(default=None, max_length=100)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    options: list[QuizOptionCreate] = Field(min_length=2)

    @model_validator(mode="after")
    def require_correct_option(self):
        if not any(option.is_correct for option in self.options):
            raise ValueError("Câu hỏi phải có ít nhất một đáp án đúng.")
        return self


class RelationCitation(BaseModel):
    source_id: int | None = None
    printed_page: int | None = None
    file_page: int | None = None


class EventRelationPublic(BaseModel):
    relation_type: str
    related_event_code: str
    related_event_title: str | None = None
    evidence_text: str | None = None
    citation: RelationCitation | None = None


class LoginRequest(StrictModel):
    username: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class RefreshRequest(StrictModel):
    refresh_token: str = Field(min_length=32, max_length=256)


class EventWrite(StrictModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str | None = None
    content: str | None = None
    start_year: int | None = None
    start_month: int | None = Field(default=None, ge=1, le=12)
    start_day: int | None = Field(default=None, ge=1, le=31)
    end_year: int | None = None
    end_month: int | None = Field(default=None, ge=1, le=12)
    end_day: int | None = Field(default=None, ge=1, le=31)
    date_text: str | None = Field(default=None, max_length=120)
    date_certainty: Literal["exact", "approximate", "unknown"] | None = None
    other_names: str | None = None
    event_type: str | None = Field(default=None, max_length=60)
    location_text: str | None = None
    context: str | None = None
    root_cause: str | None = None
    direct_cause: str | None = None
    objectives: str | None = None
    forces: str | None = None
    direct_result: str | None = None
    long_term_impact: str | None = None
    historical_significance: str | None = None
    historical_lessons: str | None = None
    period_text: str | None = None

    @model_validator(mode="after")
    def validate_year_order(self):
        if self.start_year is not None and self.end_year is not None and self.start_year > self.end_year:
            raise ValueError("start_year không được lớn hơn end_year.")
        return self


class FigureWrite(StrictModel):
    description: str | None = None
    birth_name: str | None = None
    courtesy_name: str | None = None
    aliases: str | None = None
    birth_year: int | None = None
    death_year: int | None = None
    hometown: str | None = None
    origin: str | None = None
    family_background: str | None = None
    biography: str | None = None
    titles_positions: str | None = None
    dynasty_or_period: str | None = None
    historical_role: str | None = None
    contributions: str | None = None

    @model_validator(mode="after")
    def validate_lifespan(self):
        if self.birth_year is not None and self.death_year is not None and self.birth_year > self.death_year:
            raise ValueError("birth_year không được lớn hơn death_year.")
        return self


class FigureCreate(FigureWrite):
    name: str = Field(min_length=1, max_length=150)


class PlaceWrite(StrictModel):
    source_name: str | None = Field(default=None, min_length=1, max_length=200)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_note: str | None = None
    region: str | None = Field(default=None, max_length=100)
    historical_description: str | None = None


class PlaceCreate(PlaceWrite):
    source_name: str = Field(min_length=1, max_length=200)


class SourceCitation(StrictModel):
    source_id: int = Field(gt=0)
    file_page: int = Field(ge=1)
    quote_text: str = Field(min_length=1, max_length=2000)


class EntitySourcesWrite(StrictModel):
    citations: list[SourceCitation] = Field(min_length=1, max_length=100)


class EventRelationsWrite(StrictModel):
    figure_ids: list[int] = Field(default_factory=list, max_length=200)
    place_ids: list[int] = Field(default_factory=list, max_length=200)
    dynasty_ids: list[int] = Field(default_factory=list, max_length=100)
    citations: list[SourceCitation] = Field(default_factory=list, max_length=100)


class UserCreate(StrictModel):
    username: str = Field(min_length=3, max_length=254)
    display_name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    password: str = Field(min_length=12, max_length=1024)
    role: Literal["admin", "editor", "viewer"] = "viewer"

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value):
        if not isinstance(value, str):
            return value
        normalized = value.strip().lower()
        if any(character.isspace() for character in normalized):
            raise ValueError("username không được chứa khoảng trắng.")
        return normalized

    @field_validator("display_name", mode="before")
    @classmethod
    def normalize_display_name(cls, value):
        if isinstance(value, str):
            normalized = value.strip()
            if not normalized:
                raise ValueError("display_name không được để trống.")
            return normalized
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if value is None:
            return None
        if not isinstance(value, str):
            return value
        normalized = value.strip().lower()
        if not normalized:
            return None
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("email không đúng định dạng.")
        return normalized


class UserUpdate(StrictModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    role: Literal["admin", "editor", "viewer"] | None = None
    is_active: bool | None = None

    @field_validator("display_name", mode="before")
    @classmethod
    def normalize_display_name(cls, value):
        if isinstance(value, str):
            normalized = value.strip()
            if not normalized:
                raise ValueError("display_name không được để trống.")
            return normalized
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if value is None:
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if not normalized:
                raise ValueError("email không được để trống.")
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
                raise ValueError("email không đúng định dạng.")
            return normalized
        return value

    @model_validator(mode="after")
    def reject_nulls_and_empty_updates(self):
        if not self.model_fields_set:
            raise ValueError("Gửi ít nhất một trường cần cập nhật.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Trường cập nhật không được là null.")
        return self


class AdminPasswordUpdate(StrictModel):
    password: str = Field(min_length=12, max_length=1024)


class ContentDraftTransition(StrictModel):
    target_state: Literal[
        "Draft",
        "Submitted",
        "In review",
        "Approved",
        "Rejected",
        "Published",
        "Archived",
    ]
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("note", mode="before")
    @classmethod
    def normalize_note(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value


class Pagination(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
