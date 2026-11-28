import sqlite3

from colour.composite import compose_samples
from paper.records import transaction
from proof.archive import IssuedProof, save_issued_proof
from proof.eligibility import eligible_samples


def issue_proof(database: sqlite3.Connection, paper_id: str) -> IssuedProof:
    with transaction(database, write=True):
        paper, samples = eligible_samples(database, paper_id)
        composite = compose_samples(samples)
        return save_issued_proof(database, paper, composite)
