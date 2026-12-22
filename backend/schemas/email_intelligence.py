from datetime import date
from enum import Enum
from datetime import date
from pydantic import BaseModel, ConfigDict, Field, field_validator


class EmailCategory(str, Enum):
    CLIENT = "client"
    CANDIDATE = "candidate"
    PROMOTION = "promotion"
    INTERNAL = "internal"
    MEETING = "meeting"
    OTHER = "other"


class SenderType(str, Enum):
    CLIENT = "client"
    CANDIDATE = "candidate"
    EMPLOYEE = "employee"
    VENDOR = "vendor"
    UNKNOWN = "unknown"


class Department(str, Enum):
    SALES = "sales"
    HR = "hr"
    OPERATIONS = "operations"
    FINANCE = "finance"
    TECHNICAL = "technical"
    OTHER = "other"
    UNKNOWN = "unknown"


class Urgency(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class BusinessImpact(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNKNOWN = "unknown"


class ActionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, max_length=1000)
    owner_role: str | None = Field(max_length=100)
    deadline: str | None = Field(max_length=250)


class Deadline(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_text: str = Field(min_length=1, max_length=500)
    normalized_date: str | None

    @field_validator("normalized_date")
    @classmethod
    def validate_normalized_date(cls, value):
        if value is None:
            return None

        parsed_date = date.fromisoformat(value)

        if parsed_date.isoformat() != value:
            raise ValueError("Date must use YYYY-MM-DD format")

        return value


class ExtractedEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_type: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=500)


class EmailIntelligenceOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: EmailCategory
    sender_type: SenderType
    department: Department

    summary: str = Field(min_length=1, max_length=2000)
    key_points: list[str] = Field(max_length=20)

    urgency: Urgency
    business_impact: BusinessImpact
    priority_reason: str = Field(min_length=1, max_length=1000)

    action_items: list[ActionItem] = Field(max_length=30)
    deadlines: list[Deadline] = Field(max_length=20)
    entities: list[ExtractedEntity] = Field(max_length=50)

    confidence: float = Field(ge=0.0, le=1.0)
