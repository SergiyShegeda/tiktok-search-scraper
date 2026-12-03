from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

PostType = Literal["video", "photo"]


@dataclass
class Author:
    id: str | None = None
    username: str | None = None
    nickname: str | None = None
    sec_uid: str | None = None
    avatar_url: str | None = None
    verified: bool | None = None
    bio: str | None = None
    followers: int | None = None
    following: int | None = None
    total_likes: int | None = None
    video_count: int | None = None
    profile_url: str | None = None


@dataclass
class Comment:
    id: str
    video_id: str
    text: str
    created_ts: int | None
    created_at: str | None
    likes: int | None
    reply_count: int | None
    language: str | None
    is_pinned: bool
    liked_by_author: bool | None
    author: Author
    raw: dict[str, Any]


@dataclass
class Video:
    position: int
    id: str
    post_type: PostType
    url: str
    description: str
    created_ts: int | None
    created_at: str | None
    language: str | None
    author: Author
    stats: dict[str, int | None]
    hashtags: list[str]
    mentions: list[str]
    music: dict[str, Any] | None
    media: dict[str, Any]
    flags: dict[str, Any]
    raw: dict[str, Any]
    comments_total: int | None = None
    comments_has_more: bool = False
    comments_note: str | None = None
    comments: list[Comment] = field(default_factory=list)


@dataclass
class RunError:
    stage: str
    message: str
    video_id: str | None = None


@dataclass
class Run:
    keyword: str
    started_at: str
    requested_videos: int
    finished_at: str | None = None
    collected_videos: int = 0
    source: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    errors: list[RunError] = field(default_factory=list)
    videos: list[Video] = field(default_factory=list)

    @property
    def comment_count(self) -> int:
        return sum(len(v.comments) for v in self.videos)

    def to_dict(self) -> dict[str, Any]:
        self.collected_videos = len(self.videos)
        return asdict(self)
