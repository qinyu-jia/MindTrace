"""One recording session per worker. Never consult a brain to explain its choice."""
from __future__ import annotations

from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

from .archive import Footage, TraceWriter


def revision(package):
    """Fingerprint the actual local source even outside a Git checkout."""
    digest = sha256()
    for src in sorted(Path(package).glob("*.py")):
        digest.update(src.name.encode())
        digest.update(src.read_bytes())
    return digest.hexdigest()


class Recording:
    def __init__(self, folder, identities, *, trace, video):
        self.folder = folder
        self.identities = identities
        self.trace = trace
        self.video = video
        self._resources = ExitStack()
        self._traces = {}
        self._images = {}

    def __enter__(self):
        def attach(resource):
            self._resources.callback(resource.close)
            return resource

        with self._resources:
            if self.trace:
                self._observer = attach(TraceWriter(self.folder / "observer.gz"))
            for seat in self.identities:
                if self.trace:
                    self._traces[seat] = attach(TraceWriter(self.folder / f"{seat}.gz"))
                if self.video:
                    self._images[seat] = attach(Footage(self.folder, seat))
            # Transfer all resources together only after every file opened.
            self._active = self._resources.pop_all()
        return self

    def __exit__(self, *error):
        return self._active.__exit__(*error)

    def world(self, tic, world, truth):
        if self.trace:
            self._observer.add(dict(tic=tic, world=world, truth=truth))

    def record(self, obs, choice, action, report, screen, submitted):
        seat = obs["self"]["id"]
        if self.video:
            self._images[seat].add(screen)
        if self.trace:
            origin = dict(match=self.folder.name, player=seat, uid=self.identities[seat],
                          life=obs["self"]["life"], tic=obs["tic"])
            self._traces[seat].add(dict(**obs, brain=choice, body=report, action=action,
                                        submitted=submitted, origin=origin))
