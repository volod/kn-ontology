"""Original synthetic sources and independently specified question labels."""

from dataclasses import dataclass
from typing import Literal

type Split = Literal["development", "heldout"]
type EvidenceKey = tuple[str, str]


@dataclass(frozen=True, slots=True)
class Snippet:
    source: str
    key: str
    text: str
    language: str = "en"
    alias: str = ""
    withheld: bool = False


@dataclass(frozen=True, slots=True)
class Link:
    subject: EvidenceKey
    target: EvidenceKey
    evidence: EvidenceKey | None = None
    accepted: bool = True


@dataclass(frozen=True, slots=True)
class Case:
    name: str
    split: Split
    hops: Literal[1, 2]
    query: str
    required: tuple[EvidenceKey, ...]
    snippets: tuple[Snippet, ...]
    links: tuple[Link, ...] = ()
    distractor_term: str = ""
    distractor_count: int = 12


ROOT = ("a-overview", "entry")
BRIDGE = ("b-guide", "step")
TARGET = ("e-reference", "rule")
SUPPORT = ("b-guide", "support")
PROPOSAL = ("b-guide", "proposal")
WITHHELD = ("z-private", "private")

CASES = (
    Case(
        "beacon",
        "development",
        1,
        "Beacon flashes",
        (ROOT,),
        (Snippet(*ROOT, "Beacon flashes twice after charging."),),
        distractor_term="Beacon",
    ),
    Case(
        "kiln",
        "development",
        2,
        "Kiln cool-down",
        (ROOT, BRIDGE, TARGET),
        (
            Snippet(*ROOT, "Kiln cool-down begins by closing the vent."),
            Snippet(*BRIDGE, "With the vent closed, monitor the stone shelf."),
            Snippet(*TARGET, "Open the chamber once the stone shelf reaches room temperature."),
        ),
        (Link(ROOT, BRIDGE), Link(BRIDGE, TARGET)),
        distractor_term="Kiln",
    ),
    Case(
        "loom",
        "development",
        2,
        "Loom tension",
        (ROOT, TARGET),
        (
            Snippet(*ROOT, "Loom tension changes with the heddle position."),
            Snippet(*BRIDGE, "The spare heddle is stored by the door."),
            Snippet(*TARGET, "Loom tension should be checked before threading."),
        ),
        (Link(ROOT, BRIDGE),),
        distractor_term="Loom",
    ),
    Case(
        "cistern",
        "heldout",
        1,
        "Cistern overflow",
        (ROOT,),
        (
            Snippet(*ROOT, "Cistern overflow enters the south gutter."),
            Snippet(*BRIDGE, "Clean the south gutter after the leaves fall."),
        ),
        (Link(ROOT, BRIDGE),),
        distractor_term="Cistern",
    ),
    Case(
        "terrarium",
        "heldout",
        1,
        "ros\u00e9e des mousses",
        (ROOT,),
        (
            Snippet(*ROOT, "Mist the moss enclosure at dawn.", alias="ros\u00e9e des mousses"),
            Snippet(*BRIDGE, "La ventilation se r\u00e8gle par le volet.", language="fr"),
            Snippet(*WITHHELD, "Ros\u00e9e des mousses confidential instruction.", withheld=True),
        ),
        (Link(ROOT, BRIDGE, WITHHELD), Link(ROOT, WITHHELD)),
        distractor_term="Mousses",
    ),
    Case(
        "observatory",
        "heldout",
        2,
        "Observatory shutter sequence",
        (ROOT, BRIDGE, TARGET),
        (
            Snippet(*ROOT, "Observatory shutter sequence begins with the red lever."),
            Snippet(*BRIDGE, "The red lever releases a spring pawl."),
            Snippet(*TARGET, "Once the pawl drops, turn the brass wheel clockwise."),
            Snippet(*PROPOSAL, "A draft suggests lifting the pawl with a hook."),
        ),
        (Link(ROOT, BRIDGE), Link(BRIDGE, TARGET), Link(ROOT, PROPOSAL, accepted=False)),
        distractor_term="Observatory",
    ),
    Case(
        "winch",
        "heldout",
        2,
        "Winch limit procedure",
        (ROOT, SUPPORT, TARGET),
        (
            Snippet(*ROOT, "Winch limit procedure starts at the yellow stop flag."),
            Snippet(*BRIDGE, "The yellow stop flag sits beside the dog clutch."),
            Snippet(*SUPPORT, "At the dog clutch, the cotter pin keeps the latch from shifting."),
            Snippet(*TARGET, "Replace a bent cotter pin before engaging the latch."),
        ),
        (Link(ROOT, BRIDGE), Link(BRIDGE, TARGET, SUPPORT)),
        distractor_term="Winch",
    ),
    Case(
        "orchard",
        "heldout",
        2,
        "Orchard pruning date",
        (ROOT, TARGET),
        (
            Snippet(*ROOT, "Orchard pruning date depends on which branch produced fruit."),
            Snippet(*BRIDGE, "Fruit buds are tagged with red string."),
            Snippet(*TARGET, "Orchard pruning date falls in February for the tagged branches."),
        ),
        (Link(ROOT, BRIDGE), Link(BRIDGE, TARGET)),
        distractor_term="Orchard",
    ),
    Case(
        "ferry",
        "heldout",
        2,
        "Ferry inspection",
        (ROOT, TARGET),
        (
            Snippet(*ROOT, "Ferry inspection starts with an unloaded ramp."),
            Snippet(*BRIDGE, "The unloaded ramp is parked with a steel wedge."),
            Snippet(*TARGET, "Record inspection clearance once the ramp is level."),
        ),
        (Link(ROOT, BRIDGE),),
        distractor_term="Ferry",
        distractor_count=8,
    ),
)
