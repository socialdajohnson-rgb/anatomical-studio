"""AS-010 | Byte meter for public CT series transfers. Contains no network code.

The caller supplies an iterator of received byte chunks from whichever
transport is approved later. This module decides whether a transfer may
start, counts every byte received including failures, stops a stream that
exceeds its allowance and keeps an owner-only meter that survives crashes.

Proposed limits from AS-008, pending Alex's approval:
  total cap 2 GiB including failed attempts, A/B series <= 250 MiB,
  C series <= 500 MiB, stop after two rejected downloads.

Accounting is pessimistic. Before streaming, the full allowance is
reserved in the meter. A crash leaves that reservation counted until a
person marks it interrupted, and the reserved bytes stay spent.

CLI (offline): status METER | preflight ORDER METER | resolve METER |
               reject METER POOL RANK REASON
"""
import fcntl, hashlib, json, os, sys, time

MIB = 2 ** 20
CAP_BYTES = 2 * 2 ** 30
LIMITS = {"AB": 250 * MIB, "C": 500 * MIB}
MAX_REJECTIONS = 2
TOLERANCE = 0.05  # received bytes may exceed catalog bytes by this share (archive framing)


class Refused(Exception):
    """A transfer was not allowed, or was stopped, by the meter."""


def _positive_int(value, name):
    if type(value) is not int or value <= 0:
        raise Refused(f"{name} must be a known positive byte count")
    return value


class Meter:
    def __init__(self, path, cap=CAP_BYTES, limits=LIMITS, max_rejections=MAX_REJECTIONS,
                 tolerance=TOLERANCE):
        self.path, self.cap, self.limits = path, cap, dict(limits)
        self.max_rejections, self.tolerance = max_rejections, tolerance
        self._lock = None

    # Single writer. The lock file sits beside the meter.
    def __enter__(self):
        fd = os.open(self.path + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            raise Refused("another process holds the transfer meter")
        try:
            self.state = self._load()
        except BaseException:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
            raise
        self._lock = fd
        return self

    def __exit__(self, *exc):
        fcntl.flock(self._lock, fcntl.LOCK_UN)
        os.close(self._lock)
        self._lock = None

    def _load(self):
        if not os.path.exists(self.path):
            return {"cap": self.cap, "attempts": []}
        with open(self.path) as f:
            state = json.load(f)
        if state.get("cap") != self.cap:
            raise Refused("meter cap differs from the configured cap; record a new approval instead")
        return state

    def _save(self):
        tmp = self.path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(self.state, f, indent=1, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def _need_lock(self):
        if self._lock is None:
            raise Refused("use the meter inside a with block")

    @property
    def spent(self):
        return sum(a["received"] for a in self.state["attempts"])

    def summary(self):
        counts = {}
        for a in self.state["attempts"]:
            counts[a["status"]] = counts.get(a["status"], 0) + 1
        return dict(cap=self.cap, spent=self.spent, remaining=self.cap - self.spent, attempts=counts)

    def admit(self, pool, rank, series, expected):
        """Return the byte allowance for one transfer or raise Refused."""
        self._need_lock()
        if pool not in self.limits:
            raise Refused("unknown pool")
        _positive_int(rank, "rank")
        expected = _positive_int(expected, "expected size")
        attempts = self.state["attempts"]
        if any(a["status"] == "started" for a in attempts):
            raise Refused("an earlier transfer did not finish; resolve it first")
        if sum(a["status"] == "rejected" for a in attempts) >= self.max_rejections:
            raise Refused("rejection limit reached; stop and re-plan")
        if any(a["series"] == series and a["status"] in ("received", "rejected") for a in attempts):
            raise Refused("series already transferred; no replay")
        if expected > self.limits[pool]:
            raise Refused("series exceeds the per-series limit")
        allowance = expected + int(expected * self.tolerance)
        if self.spent + allowance > self.cap:
            raise Refused("transfer could exceed the remaining allowance")
        return allowance

    def receive(self, pool, rank, series, expected, chunks, dest):
        """Stream chunks into dest under the meter. Returns the attempt record."""
        allowance = self.admit(pool, rank, series, expected)
        if os.path.exists(dest):
            raise Refused("destination already exists")
        record = dict(pool=pool, rank=rank, series=series, expected=expected, received=allowance,
                      status="started", started=time.time())
        self.state["attempts"].append(record)
        self._save()  # reservation is durable before any byte arrives
        part, digest, n = dest + ".part", hashlib.sha256(), 0
        try:
            fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as out:
                for chunk in chunks:
                    if not isinstance(chunk, (bytes, bytearray)):
                        raise TypeError("transport must yield bytes")
                    n += len(chunk)
                    if n > allowance:
                        raise Refused("received more than the allowance; stopped")
                    out.write(chunk)
                    digest.update(chunk)
                out.flush()
                os.fsync(out.fileno())
            os.link(part, dest)  # fails rather than overwriting
            os.unlink(part)
            record.update(status="received", sha256=digest.hexdigest())
            return record
        except BaseException as e:
            record.update(status="failed", reason=type(e).__name__)
            if os.path.exists(part):
                os.unlink(part)
            raise
        finally:
            record.update(received=n, ended=time.time())
            self._save()

    def resolve(self):
        """Mark unfinished transfers interrupted. Their reserved bytes stay counted."""
        self._need_lock()
        changed = 0
        for a in self.state["attempts"]:
            if a["status"] == "started":
                a.update(status="interrupted", ended=time.time())
                changed += 1
        self._save()
        return changed

    def reject(self, pool, rank, reason):
        """Record that a received series failed a later gate."""
        self._need_lock()
        hits = [a for a in self.state["attempts"]
                if a["pool"] == pool and a["rank"] == rank and a["status"] == "received"]
        if len(hits) != 1:
            raise Refused("no single received transfer with that pool and rank")
        hits[0].update(status="rejected", reason=str(reason)[:120])
        self._save()
        return hits[0]


def preflight(order, meter):
    """Offline estimate for the next A, B and C candidates. Counts only."""
    done = {a["series"] for a in meter.state["attempts"]}
    picks = [r for r in order["pools"]["AB"] if r["series"] not in done][:2]
    picks += [r for r in order["pools"]["C"] if r["series"] not in done][:1]
    planned = sum(r["bytes"] + int(r["bytes"] * meter.tolerance) for r in picks)
    left = meter.cap - meter.spent
    return dict(planned_with_tolerance=planned, remaining=left, fits=planned <= left,
                ranks=[r["rank"] for r in picks])


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "status" and len(argv) == 2:
        with Meter(argv[1]) as m:
            print(json.dumps(m.summary(), indent=1))
    elif cmd == "preflight" and len(argv) == 3:
        with open(argv[1]) as f:
            order = json.load(f)
        with Meter(argv[2]) as m:
            print(json.dumps(preflight(order, m), indent=1))
    elif cmd == "resolve" and len(argv) == 2:
        with Meter(argv[1]) as m:
            print(m.resolve(), "interrupted")
    elif cmd == "reject" and len(argv) == 5:
        with Meter(argv[1]) as m:
            m.reject(argv[2], int(argv[3]), argv[4])
            print(json.dumps(m.summary(), indent=1))
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
