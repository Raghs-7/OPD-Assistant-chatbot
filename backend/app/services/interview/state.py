"""Session-only planning state. Only reviewed statements reach the report."""

from typing import Literal

from pydantic import BaseModel, Field

type Category = Literal[
    "description",
    "course",
    "episode",
    "trigger",
    "impact",
    "visit",
    "test",
    "treatment",
    "response",
    "recurrence",
    "other",
]


class Observation(BaseModel):
    kind: Category
    text: str
    concern: str | None = None
    treatment: str | None = None


class Interview(BaseModel):
    observations: list[Observation] = Field(default_factory=list)
    topic: str = "symptoms"
    handled: set[str] = Field(default_factory=set)
    denied: set[str] = Field(default_factory=set)
    declined: set[str] = Field(default_factory=set)
    named_treatment: str | None = None
    limited: bool = False
    revising: bool = False
    replacing: int | None = None
    turns: int = 0

    def items(self, kind: str) -> list[str]:
        if kind in self.denied:
            return []
        return [x.text for x in self.observations if x.kind == kind]

    def record(self, item: Observation) -> None:
        if not any(
            o.kind == item.kind
            and o.text.casefold() == item.text.casefold()
            and o.concern == item.concern
            for o in self.observations
        ):
            self.observations.append(item)
        self.denied.discard(item.kind)
        self.handled.add(item.kind)
        self.declined.discard(item.kind)

    def replace(self, index: int, new: str | None) -> None:
        previous = self.observations.pop(index)
        if self.named_treatment == previous.text:
            self.named_treatment = new
        self.denied.discard(previous.kind)
        self.declined.discard(previous.kind)
        if new:
            self.observations.insert(index, previous.model_copy(update={"text": new}))
        for item in self.observations:
            if previous.kind == "treatment" and item.treatment == previous.text:
                item.treatment = new
            if previous.kind == "description" and item.concern == previous.text:
                item.concern = new

    def unresolved(self) -> list[str]:
        missing = []
        if self.items("treatment") and "medicine_name" not in self.handled - self.declined:
            missing.append("Name or dose of treatment tried")
        if self.items("treatment") and not self.items("response"):
            missing.append("Effect of treatment")
        if self.items("response") and "recurrence" in self.declined:
            missing.append("Whether symptoms returned after relief")
        if self.items("description"):
            missing.append("Patient’s description of the concern")
        if "visit" in self.declined:
            missing.append("Prior consultations for this concern")
        return missing
