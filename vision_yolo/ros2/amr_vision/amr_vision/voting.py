"""Xac nhan nhan qua nhieu khung hinh. Python thuan, khong phu thuoc ROS.

Moi khung hinh dong gop toi da mot phieu (detection co confidence cao nhat).
Ket qua thuoc mot trong cac trang thai da ghi o docs/GIAO_TIEP_ROS2.md:
recognized, unknown, ambiguous, timeout. (sensor_error do node quyet dinh
khi khong nhan duoc anh nao.)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

RECOGNIZED = "recognized"
UNKNOWN = "unknown"
AMBIGUOUS = "ambiguous"
TIMEOUT = "timeout"
SENSOR_ERROR = "sensor_error"

# Mot detection: (label, confidence)
Detection = Tuple[str, float]


@dataclass
class VoteConfig:
    frames: int = 10            # so khung hinh can thu
    timeout_s: float = 5.0      # thoi gian cho toi da
    min_frames: int = 5         # it hon so nay khi het gio -> timeout
    min_ratio: float = 0.6      # ti le khung hinh phai dong y voi nhan thang
    min_mean_conf: float = 0.5  # confidence trung binh toi thieu cua nhan thang

    def validate(self) -> None:
        if self.frames <= 0 or self.timeout_s <= 0:
            raise ValueError("frames va timeout_s phai > 0")
        if not 0 < self.min_frames <= self.frames:
            raise ValueError("can 0 < min_frames <= frames")
        if not 0 < self.min_ratio <= 1 or not 0 <= self.min_mean_conf <= 1:
            raise ValueError("min_ratio trong (0, 1], min_mean_conf trong [0, 1]")


@dataclass
class VoteResult:
    status: str
    label: Optional[str] = None
    confidence: Optional[float] = None   # confidence trung binh cua nhan thang
    frames_used: int = 0
    votes: Dict[str, int] = field(default_factory=dict)
    reason: str = ""

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "label": self.label,
            "confidence": self.confidence,
            "frames_used": self.frames_used,
            "votes": dict(self.votes),
            "reason": self.reason,
        }


def decide(frames: Sequence[Optional[Detection]], config: VoteConfig,
           timed_out: bool = False) -> VoteResult:
    """Ra quyet dinh tu danh sach phieu; None la khung hinh khong co detection."""
    total = len(frames)
    votes: Dict[str, int] = {}
    conf_sum: Dict[str, float] = {}
    for item in frames:
        if item is None:
            continue
        label, conf = item
        votes[label] = votes.get(label, 0) + 1
        conf_sum[label] = conf_sum.get(label, 0.0) + float(conf)

    if timed_out and total < config.min_frames:
        return VoteResult(TIMEOUT, frames_used=total, votes=votes,
                          reason=f"chi co {total}/{config.min_frames} khung hinh truoc khi het gio")
    if not votes:
        return VoteResult(UNKNOWN, frames_used=total, votes=votes,
                          reason="khong khung hinh nao co detection")

    # Sap xep on dinh: nhieu phieu hon truoc, hoa thi theo ten nhan.
    ranked = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))
    best_label, best_votes = ranked[0]
    ratio = best_votes / total
    mean_conf = round(conf_sum[best_label] / best_votes, 4)

    if len(ranked) > 1 and ranked[1][1] == best_votes:
        return VoteResult(AMBIGUOUS, frames_used=total, votes=votes,
                          reason=f"hoa phieu giua {best_label} va {ranked[1][0]}")
    if ratio < config.min_ratio:
        detected = sum(votes.values())
        if detected / total < config.min_ratio:
            return VoteResult(UNKNOWN, frames_used=total, votes=votes,
                              reason=f"chi {detected}/{total} khung hinh co detection")
        return VoteResult(AMBIGUOUS, frames_used=total, votes=votes,
                          reason=f"{best_label} chi dat {best_votes}/{total} phieu")
    if mean_conf < config.min_mean_conf:
        return VoteResult(UNKNOWN, label=None, confidence=mean_conf, frames_used=total, votes=votes,
                          reason=f"confidence trung binh cua {best_label} = {mean_conf} qua thap")
    return VoteResult(RECOGNIZED, label=best_label, confidence=mean_conf,
                      frames_used=total, votes=votes)


class Observation:
    """Mot lan quan sat: gom phieu theo thoi gian roi ra quyet dinh."""

    def __init__(self, config: VoteConfig, started_at: float):
        config.validate()
        self.config = config
        self.started_at = started_at
        self.frames: List[Optional[Detection]] = []

    def add_frame(self, detections: Sequence[Detection]) -> None:
        """detections: cac (label, confidence) cua MOT khung hinh."""
        best = max(detections, key=lambda d: d[1]) if detections else None
        self.frames.append(best)

    def poll(self, now: float) -> Optional[VoteResult]:
        """Tra ket qua khi du khung hinh hoac het gio; None neu can cho tiep."""
        if len(self.frames) >= self.config.frames:
            return decide(self.frames, self.config)
        if now - self.started_at >= self.config.timeout_s:
            return decide(self.frames, self.config, timed_out=True)
        return None
