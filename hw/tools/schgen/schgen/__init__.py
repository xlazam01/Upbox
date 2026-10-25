"""UpBox schematic generator (ADR 0008): block code places parts on Pages, Project writes KiCad 10 files."""
from .page import Page
from .project import Project

__all__ = ["Page", "Project"]
