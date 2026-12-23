"""Patient-reported facts and a per-visit queue of unanswered questions."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.interview.state import Interview

type Frequency = Literal["Rarely", "Occasionally", "Frequently", "All the time"]
type SymptomField = Literal["duration", "severity", "frequency", "notes"]
type ProfileField = Literal["name", "age", "gender", "history", "medications", "lifestyle"]
type Slot = (
    SymptomField
    | ProfileField
    | Literal["symptoms", "other_symptoms", "review", "edit", "complete", "followup"]
)


class Prompt(BaseModel):
    field: Slot
    text: str
    choices: list[str] = Field(default_factory=list)
    complete: bool = False


class Symptom(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    name: str
    duration: str | None = None
    severity: int | None = Field(None, ge=1, le=10)
    frequency: Frequency | None = None
    frequency_detail: str | None = None
    notes: str | None = None


class Question(BaseModel):
    field: Slot
    symptom: str | None = None


PROFILE: dict[ProfileField, str] = {
    "name": "Name",
    "age": "Age",
    "gender": "Gender",
    "history": "Medical history",
    "medications": "Medications",
    "lifestyle": "Lifestyle",
}


def _initial_questions() -> list[Question]:
    return [
        Question(field="symptoms"),
        Question(field="other_symptoms"),
        *(Question(field=key) for key in PROFILE),
        Question(field="review"),
    ]


class Intake(BaseModel):
    """The queue records progress independently of facts, so skipping never invents a value."""

    model_config = ConfigDict(validate_assignment=True)

    symptoms: list[Symptom] = Field(default_factory=list)
    name: str | None = None
    age: int | None = Field(None, ge=0, le=120)
    gender: str | None = None
    history: str | None = None
    medications: str | None = None
    lifestyle: str | None = None
    questions: list[Question] = Field(default_factory=_initial_questions)
    retries: int = 0
    interview: Interview | None = None
    suggestions: list[str] = Field(default_factory=list)

    @property
    def field(self) -> Slot:
        return self.questions[0].field if self.questions else "complete"

    @property
    def active(self) -> str | None:
        return self.questions[0].symptom if self.questions else None

    def find(self, name: str) -> Symptom | None:
        return next((s for s in self.symptoms if s.name == name), None)
