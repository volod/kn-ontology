"""Rights and verification vocabulary shared by ontology producers and consumers."""

from typing import Final, Literal, get_args

from rdflib import URIRef

# An operator declares one of these classes at projection; consumers enforce egress.
REDISTRIBUTABLE: Final = "redistributable"
LOCAL_ONLY: Final = "local-only"
RedistributionClass = Literal["redistributable", "local-only"]
REDISTRIBUTION_CLASSES: tuple[RedistributionClass, ...] = get_args(RedistributionClass)

VerificationState = Literal["verified", "unverified"]
VERIFICATION_STATES: tuple[VerificationState, ...] = get_args(VerificationState)
KN_SEMANTIC_NAMESPACE: Final = (
    "urn:publicid:%2B:IDN+summa.dev:NONSGML+KN+Event+Horizon+Vocabulary:EN#semantic/"
)
SKOS_VERIFICATION_PREDICATE: Final = URIRef(KN_SEMANTIC_NAMESPACE + "verificationState")
