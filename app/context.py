"""Composition root: wires paths, settings, database and services together."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import AppPaths, AppSettings
from app.database.session import Database
from app.services.analysis_service import AnalysisService
from app.services.changes_service import ChangesService
from app.services.import_service import ImportService
from app.services.observation_service import ObservationService
from app.services.pending_service import PendingRequestService
from app.services.query_service import QueryService
from app.services.review_service import ReviewService
from app.services.whitelist_service import WhitelistService


@dataclass
class AppContext:
    paths: AppPaths
    db: Database
    demo: bool = False
    settings: AppSettings = field(default_factory=AppSettings)

    def __post_init__(self) -> None:
        self.analysis = AnalysisService(self.db, lambda: self.settings)
        self.importer = ImportService(self.db, self.analysis)
        self.whitelist = WhitelistService(self.db, self.analysis)
        self.reviews = ReviewService(self.db, self.analysis)
        self.observations = ObservationService(self.db, self.analysis)
        self.queries = QueryService(self.db)
        self.pending = PendingRequestService(self.db)
        self.changes = ChangesService(self.db)

    @classmethod
    def open(cls, root: Path, *, demo: bool = False) -> AppContext:
        paths = AppPaths(root)
        paths.ensure()
        db = Database(paths.database).initialize()
        return cls(paths=paths, db=db, demo=demo, settings=AppSettings.load(paths.settings_file))

    @classmethod
    def in_memory(cls, settings: AppSettings | None = None) -> AppContext:
        import tempfile

        root = Path(tempfile.mkdtemp(prefix="instaclean-mem-"))
        return cls(paths=AppPaths(root), db=Database(None).initialize(),
                   settings=settings or AppSettings())

    def save_settings(self, settings: AppSettings) -> None:
        self.settings = settings
        settings.save(self.paths.settings_file)
        self.analysis.recompute()

    def close(self) -> None:
        self.db.dispose()
