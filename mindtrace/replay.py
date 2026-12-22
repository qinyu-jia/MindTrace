"""Read-only old/new archive adapter. No simulation or decision imports."""
from functools import lru_cache
from gzip import GzipFile
from io import BytesIO
import json

from .archive import dumps, read_trace

try:
    # Optional acceleration at the HTTP boundary only. Audit tools and the
    # simulation keep the original codec and on-disk format.
    from orjson import dumps as encode_packet, loads as decode_packet
except ImportError:
    decode_packet = json.loads

    def encode_packet(frame):
        return dumps(frame).encode()


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


# Four matched 100-round ledgers should fit at once. These are small
# immutable manifest summaries, never uncompressed frames or movies.
@lru_cache(1024)
def catalog_entry(folder):
    """Read-only metadata. Never expose another mind through the participant API."""
    m = load(folder / "manifest.json")
    # A career reference can point to a map-only round between two videos.
    if not m["trace"] or (not m["video"] and not m.get("career")):
        return None
    if m.get("career") and (folder / "after.json").is_file():
        saved = load(folder / "after.json")
        m["final_drives"] = {uid: snap["drives"] for uid, snap in saved.items()}
    if not m.get("distinct_starts"):
        # Surface initial telefrags in old recordings without modifying history.
        try:
            with (folder / "observer.gz").open("rb") as raw, GzipFile(fileobj=raw) as src:
                first = json.loads(src.readline())["full"]
                m["initial_deaths"] = [p["id"] for p in first["world"] if p["dead"]]
        except (KeyError, OSError, ValueError, EOFError):
            m["initial_deaths"] = None
    return m


@lru_cache(32)
def offsets(folder, player):
    return load(folder / f"{player}.idx")


def frames(folder, player, *, decode=json.loads):
    m = load(folder / "manifest.json")
    paired = zip(read_trace(folder / f"{player}.gz", decode=decode),
                 read_trace(folder / "observer.gz", decode=decode), strict=True)
    count = 0
    for role, world in paired:
        if (role["tic"] != world["tic"] or role["self"]["id"] != player
                or role["tic"] != m["first_tic"] + count * m["step"]):
            raise ValueError("轨迹时间或身份不同步")
        if m.get("schema") == 2:
            origin = role["origin"]
            seat = int(player[1:]) - 1
            if seat >= len(world["world"]) or role["self"] != world["world"][seat]:
                raise ValueError("个人状态与观战采样不一致")
            if (origin["match"] != m["id"] or origin["tic"] != role["tic"]
                    or origin["player"] != player or origin["life"] != role["self"]["life"]
                    or origin["uid"] != m["players"][seat]["uid"]):
                raise ValueError("档案定位冲突")
        # Avoid overwriting subjective fields with arbitrary observer metadata.
        yield {**role, "world": world["world"], "truth": world["truth"]}
        count += 1
    if count != m["frames"]:
        raise ValueError("轨迹不完整")


@lru_cache(5)
def stream(folder, player):
    # Compress incrementally. Keep only the compressed packet between requests.
    out = BytesIO()
    with GzipFile(fileobj=out, mode="wb", compresslevel=2, mtime=0) as data:
        data.write(b"[")
        for i, frame in enumerate(frames(folder, player, decode=decode_packet)):
            if i:
                data.write(b",")
            data.write(encode_packet(frame))
        data.write(b"]")
    return out.getvalue()
