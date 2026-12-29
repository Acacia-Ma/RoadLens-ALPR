"""Conservative short-gap plate association for video, with explainable votes."""

from collections import Counter
from dataclasses import dataclass, field

from .recognition import Reading, needs_attention


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h
    return w * h / max(1, union)


@dataclass
class Track:
    index: int
    first: int
    last: int = -1
    box: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    votes: Counter = field(default_factory=Counter)
    best: dict = field(default_factory=dict)

    def add(self, reading, frame):
        info = reading.info
        text = info["number"]
        if self.last >= 0 and frame > self.last + 1:
            self.gaps.append([self.last + 1, frame])
        # Keep the union of overlapping detections for per-frame redaction.
        self.last, self.box = frame, info.get("maskBox", info["box"])
        self.votes[text] += 1
        quality = info["score"] * info["ocr"]
        if text not in self.best or quality > self.best[text][0]:
            self.best[text] = (quality, frame, reading)

    def match(self, reading):
        overlap = iou(self.box, reading.info.get("maskBox", reading.info["box"]))
        number = reading.info["number"]
        if overlap < 0.22:
            return 0
        majority = self.votes.most_common(1)[0][0]
        if number and majority:
            if number == majority:
                return overlap + 0.3
            diff = abs(len(majority) - len(number)) + sum(a != b for a, b in zip(majority, number))
            if diff > 2 or (diff == 2 and overlap < 0.55):
                return 0
        return overlap

    def result(self, fps):
        # Non-empty reads take precedence. Resolve ties with the best frame.
        winner = max(self.votes, key=lambda n: (bool(n), self.votes[n], self.best[n][0]))
        _, frame, sample = self.best[winner]
        variants = []
        for text, count in self.votes.most_common():
            _, index, best = self.best[text]
            variants.append(
                dict(
                    number=text,
                    hits=count,
                    frame=index,
                    at=round(index / fps, 4),
                    score=best.info["score"],
                    ocr=best.info["ocr"],
                )
            )
        info = dict(
            sample.info,
            gaps=self.gaps,
            hits=sum(self.votes.values()),
            variants=variants,
            first=self.first,
            last=self.last,
            frame=frame,
            at=round(frame / fps, 4),
        )
        info["reasons"] = needs_attention(info)
        return Reading(info, sample.crop)


class Tracker:
    def __init__(self, fps):
        self.fps = fps
        self.gap = min(8, max(2, round(fps * 0.22)))
        self.tracks = []
        self.live = []
        self.timeline = []

    def update(self, readings):
        frame = len(self.timeline)
        self.live = [t for t in self.live if frame - t.last <= self.gap]
        candidates = [(t.match(r), t.index, i) for t in self.live for i, r in enumerate(readings)]
        assigned, used = {}, set()
        for score, idx, i in sorted(candidates, reverse=True):
            if score and i not in assigned and idx not in used:
                assigned[i] = self.tracks[idx]
                used.add(idx)
        row = []
        for i, reading in enumerate(readings):
            track = assigned.get(i)
            if track is None:
                track = Track(len(self.tracks), frame)
                self.tracks.append(track)
                self.live.append(track)
            else:
                # Also mask short gaps between two matched detections.
                for f in range(track.last + 1, frame):
                    ratio = (f - track.last) / (frame - track.last)
                    target = reading.info.get("maskBox", reading.info["box"])
                    box = [round(a + (b - a) * ratio) for a, b in zip(track.box, target)]
                    self.timeline[f].append([track.index, *box])
            track.add(reading, frame)
            row.append([track.index, *track.box])
        self.timeline.append(row)

    def alternatives(self):
        for track in self.tracks:
            if len(track.votes) > 1:
                for index, (text, _) in enumerate(track.votes.most_common()):
                    yield track.index, index, track.best[text][2].crop

    def results(self):
        return [t.result(self.fps) for t in self.tracks]
