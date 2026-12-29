"""Opt-in local drop folders. Never moves or edits the user's source files."""

import hashlib
import io
import json
import logging
import os
import re
import stat
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from PIL import Image

from . import records, tiles
from .config import IMAGE_TYPES, MAX_IMAGE, MAX_VIDEO, VIDEO_TYPES, InvalidInput, StaleRecord
from .repository import encode, now

log = logging.getLogger(__name__)
INTERVAL = 5
STABLE = 4
BATCH_SIZE = 12
DEFAULT = dict(
    enabled=False,
    threshold=30,
    enhanced=False,
    readTime=True,
    dedupe=True,
    channels=[dict(folder="", station="", direction="unknown")],
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS inbox_config (
 id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL, version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS inbox_files (
 ref TEXT PRIMARY KEY, signature TEXT NOT NULL, name TEXT NOT NULL, folder TEXT NOT NULL,
 job TEXT, state TEXT NOT NULL, reason TEXT NOT NULL, updated INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS inbox_recent ON inbox_files(updated);
CREATE INDEX IF NOT EXISTS inbox_state ON inbox_files(state);
CREATE TABLE IF NOT EXISTS inbox_seen (
 folder TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(folder,digest)
);
"""
STAMP = re.compile(
    r"(?<!\d)((?:19|20)\d{2})[-_.]?(\d{2})[-_.]?(\d{2})[T _.-]?(\d{2})[-_.:]?(\d{2})[-_.:]?(\d{2})(?!\d)"
)
RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", re.I)


def parse_time(parts, offset=None):
    if offset:
        match = re.fullmatch(r"([+-])(\d{2}):(\d{2})", offset)
        if not match:
            return None
        sign, h, m = match.groups()
        if int(m) >= 60 or int(h) * 60 + int(m) > 840:
            return None
        zone = timezone(timedelta(minutes=(1 if sign == "+" else -1) * (int(h) * 60 + int(m))))
    else:
        zone = None
    try:
        dt = datetime(*map(int, parts), tzinfo=zone)
        stamp = dt.timestamp()
        if not zone and datetime.fromtimestamp(stamp) != dt:
            return None
        return int(stamp * 1000) if 0 <= stamp < 4102444800 else None
    except (ValueError, OSError, OverflowError):
        return None


def capture_time(stream, path):
    if path.suffix.lower() in (".jpeg", ".jpg"):
        try:
            head = stream.read(1024**2)
            with Image.open(io.BytesIO(head), formats=["JPEG"]) as img:
                exif = img.getexif().get_ifd(0x8769)
                match = re.fullmatch(
                    r"(\d{4}):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)", str(exif.get(0x9003, ""))
                )
                if match:
                    captured = parse_time(match.groups(), exif.get(0x9011))
                    if captured is not None:
                        return dict(captured=captured, timeSource="exif")
        except Exception:
            # Incomplete or corrupt EXIF must not discard a usable filename or frame.
            pass
        finally:
            stream.seek(0)
    hits = STAMP.findall(unicodedata.normalize("NFKC", path.stem))
    if len(hits) == 1:
        captured = parse_time(hits[0])
        if captured is not None:
            return dict(captured=captured, timeSource="filename")
    return dict(captured=None)


def validate(cfg):
    if (
        not isinstance(cfg, dict)
        or not isinstance(cfg.get("channels"), list)
        or not 1 <= len(cfg["channels"]) <= 12
    ):
        raise InvalidInput("请配置 1 至 12 个收件目录")
    if type(cfg.get("threshold")) is not int or not 5 <= cfg["threshold"] <= 95:
        raise InvalidInput("检测阈值应为 5% 到 95% 的整数")
    clean = {"channels": [], "threshold": cfg["threshold"]}
    for key in ("enabled", "readTime", "enhanced", "dedupe"):
        if type(cfg.get(key)) is not bool:
            raise InvalidInput("收件选项无效")
        clean[key] = cfg[key]
    used = set()
    for item in cfg["channels"]:
        if not isinstance(item, dict):
            raise InvalidInput("收件目录配置无效")
        folder = records.label(item.get("folder"), 32, "子目录")
        if not re.fullmatch(r"[\w \-]*", folder) or RESERVED.fullmatch(folder):
            raise InvalidInput("子目录限一级，可用中文、字母、数字、空格、短横线与下划线")
        if folder.casefold() in used:
            raise InvalidInput("每个目录只能设置一次，留空表示收件根目录")
        used.add(folder.casefold())
        ctx = records.context({"station": item.get("station"), "direction": item.get("direction")})
        channel = dict(folder=folder, station=ctx["station"], direction=ctx["direction"])
        if "profile" in item:
            profile = item["profile"]
            if (
                not isinstance(profile, dict)
                or type(profile.get("threshold")) is not int
                or not 5 <= profile["threshold"] <= 95
                or type(profile.get("enhanced")) is not bool
            ):
                raise InvalidInput("收件目录的识别方案无效")
            channel["profile"] = dict(
                threshold=profile["threshold"],
                enhanced=profile["enhanced"],
                plan=tiles.strategy(profile.get("plan", {})),
            )
        clean["channels"].append(channel)
    return clean


class Duplicate(Exception):
    pass


class Changed(Exception):
    pass


def signature(info):
    return f"{info.st_dev}-{info.st_ino}-{info.st_size}-{info.st_mtime_ns}"


def regular(info):
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    )


def identity(folder, name):
    relative = os.path.normcase(folder + "/" + name)
    return hashlib.sha256(relative.encode("utf8")).hexdigest()


class Receipt:
    """Hash the exact bytes queued for recognition. A receipt and job commit together."""

    def __init__(self, owner, version, stream, path, ref, signature, folder, dedupe):
        self.owner, self.version, self.stream, self.path = owner, version, stream, path
        self.ref, self.signature, self.folder, self.dedupe = ref, signature, folder, dedupe
        self.hash = hashlib.sha256()

    def read(self, n):
        if self.owner.version != self.version or self.owner.queue.stopping.is_set():
            raise Changed
        chunk = self.stream.read(n)
        self.hash.update(chunk)
        if not chunk:
            info = self.path.lstat()
            if (
                not regular(info)
                or signature(info) != self.signature
                or signature(os.fstat(self.stream.fileno())) != self.signature
                or self.path.resolve() != self.path
            ):
                raise Changed
        return chunk

    def record(self, db, key):
        if self.owner.version != self.version or self.owner.queue.stopping.is_set():
            raise Changed
        check_version(db, self.version)
        seen = db.execute(
            "INSERT OR IGNORE INTO inbox_seen VALUES(?,?)",
            (os.path.normcase(self.folder), self.hash.hexdigest()),
        ).rowcount
        if self.dedupe and not seen:
            raise Duplicate
        log_file(db, self.ref, self.signature, "", self.folder, key, "added", "")


def check_version(db, expected):
    row = db.execute("SELECT version FROM inbox_config WHERE id=1").fetchone()
    if (row[0] if row else 0) != expected:
        raise Changed


def log_file(db, ref, sig, name, folder, key, state, reason):
    db.execute(
        "INSERT OR REPLACE INTO inbox_files VALUES (?,?,?,?,?,?,?,?)",
        (ref, sig, name, folder, key, state, reason, now()),
    )


class Inbox:
    def __init__(self, queue):
        self.queue = queue
        self.root = queue.path.parent.resolve() / "inbox"
        with queue.catalog.db() as db:
            db.executescript(SCHEMA)
            row = db.execute("SELECT * FROM inbox_config WHERE id=1").fetchone()
        self.version = row["version"] if row else 0
        self.config = validate(json.loads(row["config"])) if row else validate(DEFAULT)
        self.lock = threading.RLock()
        self.signal = threading.Event()
        self.candidates = {}
        self.first_channel = 0
        self.info = dict(scanned=None, waiting=0, error="", checking=False)
        self.worker = threading.Thread(target=self.run, name="inbox", daemon=True)

    def prepare(self, cfg):
        for path in [self.root, *[self.root / c["folder"] for c in cfg["channels"] if c["folder"]]]:
            if path.resolve() != path or path.is_symlink():
                raise InvalidInput("收件目录不能是链接或重定向目录")
            path.mkdir(exist_ok=True)
            if not path.is_dir() or path.resolve() != path:
                raise InvalidInput("请检查收件目录和访问权限")

    def configure(self, cfg):
        clean = validate(cfg)
        with self.lock:
            if type(cfg.get("version")) is not int or cfg["version"] != self.version:
                raise StaleRecord("收件规则已修改，请重新加载")
            if clean["enabled"]:
                try:
                    self.prepare(clean)
                except (OSError, RuntimeError) as exc:
                    raise InvalidInput("无法创建收件目录，请检查目录名和写入权限") from exc
            with self.queue.catalog.db(True) as db:
                db.execute(
                    "INSERT OR REPLACE INTO inbox_config VALUES(1,?,?)",
                    (encode(clean), self.version + 1),
                )
            self.version += 1
            self.config = clean
            self.info.update(waiting=0, error="", scanned=None)
            self.signal.set()
        return self.status()

    def status(self):
        with self.lock, self.queue.catalog.db() as db:
            events = db.execute("""SELECT f.ref, CASE WHEN f.state='added' THEN COALESCE(j.name,'已删除任务') ELSE f.name END AS name,
                    f.folder,f.reason,f.updated,f.state, CASE WHEN t.job IS NULL THEN j.id END AS job,
                    j.state AS recognition,t.job IS NOT NULL AS trashed
                    FROM inbox_files f LEFT JOIN jobs j ON j.id=f.job LEFT JOIN trash t ON j.id=t.job
                    ORDER BY f.updated DESC,f.rowid DESC LIMIT 60""")
            counts = {
                r[0]: r[1] for r in db.execute("SELECT state,COUNT(*) FROM inbox_files GROUP BY state")
            }
            return dict(
                **self.info,
                root=str(self.root),
                config=dict(self.config, version=self.version),
                interval=INTERVAL,
                counts=counts,
                events=[dict(r) for r in events],
            )

    def check(self, retry=None):
        with self.lock:
            if not self.config["enabled"]:
                raise StaleRecord("请先启用自动收件")
            if retry is not None:
                if not isinstance(retry, str):
                    raise InvalidInput("无效的收件记录")
                with self.queue.catalog.db(immediate=True) as db:
                    if not db.execute(
                        "UPDATE inbox_files SET signature='' WHERE ref=? AND state='error'", (retry,)
                    ).rowcount:
                        raise StaleRecord("文件状态已更新")
            self.signal.set()

    def run(self):
        while not self.queue.stopping.is_set():
            self.signal.clear()
            if self.queue.stopping.is_set():
                break
            if self.config["enabled"]:
                try:
                    self.scan()
                except Exception:
                    log.exception("Could not read inbox")
                    self.info.update(error="扫描失败，稍后将自动重试", checking=False)
            self.signal.wait(INTERVAL if self.config["enabled"] else None)

    def scan(self, clock=None):
        with self.lock:
            cfg, version = self.config, self.version
            if not cfg["enabled"] or self.info["checking"]:
                return
            self.info["checking"] = True
        clock = time.monotonic() if clock is None else clock
        next_round = {}
        message = ""
        try:
            with self.queue.catalog.db() as db:
                known = dict(db.execute("SELECT ref,signature FROM inbox_files"))
            slots = max(0, min(BATCH_SIZE, 30 - len(self.queue.catalog.pulse()["active"])))
            # Rotate the first channel to prevent a busy entrance from starving other feeds.
            channels = cfg["channels"]
            start = self.first_channel % len(channels)
            self.first_channel = (start + 1) % len(channels)
            for channel in channels[start:] + channels[:start]:
                folder = channel["folder"]
                directory = self.root / folder
                try:
                    if directory.resolve() != directory or not directory.is_dir():
                        raise OSError
                    for path in directory.iterdir():
                        if self.queue.stopping.is_set() or self.version != version:
                            return
                        if (
                            path.name.startswith((".", "~"))
                            or path.suffix.lower() not in IMAGE_TYPES | VIDEO_TYPES
                        ):
                            continue
                        ref = identity(folder, path.name)
                        try:
                            info = path.lstat()
                            if (
                                not regular(info)
                                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN
                            ):
                                continue
                        except (OSError, RuntimeError):
                            message = "有文件暂时不可读，稍后将重试"
                            continue
                        sig = signature(info)
                        if known.get(ref) == sig:
                            continue
                        prev = self.candidates.get(ref)
                        since = prev[2] if prev and prev[:2] == (version, sig) else clock
                        if clock - since < STABLE or slots == 0:
                            next_round[ref] = (version, sig, since)
                            continue
                        slots -= 1
                        try:
                            # Only resolve new, stable files. The directory is checked above
                            # and the final open handle is checked again before reading any bytes.
                            if path.resolve() != path:
                                continue
                            self.collect(path, ref, sig, info.st_size, cfg, channel, version)
                        except Changed:
                            next_round[ref] = (version, sig, clock)
                except (OSError, RuntimeError):
                    message = "有收件目录无法读取，请检查目录是否被移动或重新保存规则"
        finally:
            with self.lock:
                self.info["checking"] = False
                self.candidates = next_round
                if self.version == version:
                    self.info.update(scanned=now(), waiting=len(next_round), error=message)

    def collect(self, path, ref, sig, size, cfg, channel, version):
        folder = channel["folder"]
        state = "error"
        try:
            if size <= 0:
                raise InvalidInput("文件为空")
            maximum = MAX_VIDEO if path.suffix.lower() in VIDEO_TYPES else MAX_IMAGE
            if size > maximum:
                raise InvalidInput("文件过大，超过 " + str(maximum // 1024**2) + " MiB")
            if len(path.name) > 220:
                raise InvalidInput("文件名过长，请缩短后重试")
            with path.open("rb") as stream:
                info = os.fstat(stream.fileno())
                if not regular(info) or signature(info) != sig or path.resolve() != path:
                    raise Changed
                evidence = capture_time(stream, path) if cfg["readTime"] else dict(captured=None)
                ctx = dict(station=channel["station"], direction=channel["direction"], **evidence)
                receipt = Receipt(self, version, stream, path, ref, sig, folder, cfg["dedupe"])
                settings = channel.get("profile", cfg)
                self.queue.add(
                    receipt,
                    path.name,
                    settings["threshold"] / 100,
                    enhanced=settings["enhanced"],
                    plan=settings.get("plan"),
                    context=ctx,
                    receipt=receipt,
                )
                return
        except Duplicate:
            state, reason = "duplicate", "同目录已有相同内容"
        except InvalidInput as exc:
            reason = str(exc)
        except OSError:
            reason = "文件不可读或空间不足，请检查后重试"
        # A worker may publish progress between the version read and the receipt.
        # Acquire the writer first so this WAL snapshot never has to be upgraded.
        with self.queue.catalog.db(immediate=True) as db:
            check_version(db, version)
            log_file(db, ref, sig, path.name, folder, None, state, reason)
