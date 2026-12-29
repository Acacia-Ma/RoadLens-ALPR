"""Validate normalized polygon regions saved with a video."""

from .config import InvalidInput, StaleRecord


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def intersects(a, b, c, d):
    for i in (0, 1):
        if max(a[i], b[i]) < min(c[i], d[i]) or max(c[i], d[i]) < min(a[i], b[i]):
            return False
    return cross(a, b, c) * cross(a, b, d) <= 0 and cross(c, d, a) * cross(c, d, b) <= 0


def valid_polygon(points):
    if not isinstance(points, list) or not 3 <= len(points) <= 12:
        return False
    if not all(
        isinstance(p, list) and len(p) == 2 and all(type(v) is int and 0 <= v <= 10000 for v in p)
        for p in points
    ):
        return False
    n = len(points)
    if len(set(map(tuple, points))) != n:
        return False
    area = 0
    for i, a in enumerate(points):
        b = points[(i + 1) % n]
        c = points[(i + 2) % n]
        if cross(a, b, c) == 0 and sum((b[j] - a[j]) * (c[j] - b[j]) for j in range(2)) < 0:
            return False
        area += a[0] * b[1] - b[0] * a[1]
        for j in range(i + 2, n):
            if i or j < n - 1:
                if intersects(a, b, points[j], points[(j + 1) % n]):
                    return False
    return abs(area) >= 100000


def configuration(job, incoming):
    if job["kind"] != "video" or job["state"] != "done":
        raise StaleRecord("仅已完成的视频可保存分析区域")
    if (
        not isinstance(incoming, dict)
        or not isinstance(incoming.get("items"), list)
        or len(incoming["items"]) > 6
    ):
        raise InvalidInput("每个视频最多配置 6 个区域")
    version = job.get("zones", {}).get("version", 0)
    if type(incoming.get("version")) is not int or incoming["version"] != version:
        raise StaleRecord("分析区域已被其他窗口修改，请重新打开视频")
    names = set()
    items = []
    for row in incoming["items"]:
        if not isinstance(row, dict) or not valid_polygon(row.get("points")):
            raise InvalidInput("请使用 3 至 12 个角点，区域不能过小或自交")
        name = row.get("name")
        if (
            not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 24
            or not name.strip().isprintable()
            or name.strip() in names
        ):
            raise InvalidInput("请填写不重复的区域名称，最长 24 个字")
        names.add(name.strip())
        # Tenths of a second avoid floating point drift in comparisons.
        limit = row.get("limit")
        if type(limit) is not int or not 1 <= limit <= 36000:
            raise InvalidInput("停留时限应在 0.1 至 3600 秒之间")
        items.append(dict(name=name.strip(), points=row["points"], limit=limit))
    return dict(version=version + 1, items=items)
