"""Flood-report pipeline: collect -> extract -> verify -> score -> review queue.

Nothing here accepts a report. It only writes status=pending rows to
data/incidents_candidates.csv; a named reviewer moves them into
data/incidents.csv with pipeline/review_candidates.py.
"""
