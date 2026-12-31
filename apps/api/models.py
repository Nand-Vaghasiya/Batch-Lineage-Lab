"""Request contracts. Reject unknown fields, floats, numeric strings and booleans."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{1,19}$")]
Qty = Annotated[int, Field(gt=0, le=1_000_000)]
Internal = Literal["MILL", "DEPOT"]
Location = Literal["MILL", "DEPOT", "DISPATCH"]
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=60, pattern=r"^[^\p{C}]+$"
    ),
]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Login(Payload):
    user: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    password: str = Field(min_length=1, max_length=256, repr=False)


class Input(Payload):
    lot: Code
    qty: Qty


class Output(Input):
    name: Name


class Receipt(Output):
    location: Internal


class Transform(Payload):
    location: Internal
    inputs: list[Input] = Field(min_length=1, max_length=12)
    outputs: list[Output] = Field(min_length=1, max_length=12)


class Movement(Input):
    src: Internal
    dst: Location


class Draft(Payload):
    lot: Code
    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=240, pattern=r"^[^\p{C}]+$"
        ),
    ]


class Confirmation(Payload):
    lineage_version: int = Field(ge=0, le=2**53 - 1)
    stock_version: int = Field(ge=0, le=2**53 - 1)


class Disposition(Input):
    location: Location
    kind: Literal["RETURN", "DISPOSE"]


class Lot(Payload):
    lot: Code
    name: Name


class Edge(Payload):
    parent: Code
    child: Code
    qty: Qty


class Balance(Payload):
    lot: Code
    location: Location
    available: int
    held: int


class Target(Input):
    location: Location


class Case(Confirmation):
    id: UUID
    lot: Code
    reason: str
    status: Literal[
        "DRAFT", "PREVIEWED", "QUARANTINED", "RECONCILING", "CLOSED", "CANCELLED"
    ]
    scope: list[Code]
    targets: list[Target]


class LedgerRow(Input):
    action: str
    src: Location | None
    dst: Location | None
    at: datetime


class AuditRow(Payload):
    action: str
    user: str
    detail: str
    at: datetime


class Snapshot(Confirmation):
    user: str | None
    role: Literal["controller", "clerk", "auditor"] | None
    csrf: str | None
    locations: list[Location]
    lots: list[Lot]
    edges: list[Edge]
    balances: list[Balance]
    cases: list[Case]
    movements: list[LedgerRow]
    audit: list[AuditRow]
    reconciled: bool
