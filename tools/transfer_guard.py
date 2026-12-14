"""AS-010 | Byte meter for public CT series transfers. Contains no network code.

The caller supplies an iterator of received byte chunks from whichever
transport is approved later. This module decides whether a transfer may
start, counts every byte received including failures, stops a stream that
exceeds its allowance and keeps an owner-only meter that survives crashes.

Pilot limits from AS-008, adopted in AS-125:
  total cap 2 GiB including failed attempts, A/B series <= 250 MiB,
  C series <= 500 MiB, stop after two rejected downloads.

Accounting is pessimistic. Before streaming, the full allowance is
reserved in the meter. A crash leaves that reservation counted until a
person marks it interrupted, and the reserved bytes stay spent.

CLI (offline): status METER | preflight ORDER METER | resolve METER |
               reject METER POOL RANK REASON
"""
import fcntl, hashlib, json, os, sys, time, tempfile

if __package__:
    from .meter_check import validate_meter
else:
    from meter_check import validate_meter


def _unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate field")
    return record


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
        fd = os.open(self.path + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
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
        try:
            if not os.path.lexists(self.path):
                state = {"cap": self.cap, "attempts": []}
            else:
                with os.fdopen(os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW), 'r') as f:
                    state = json.load(f, object_pairs_hook=_unique)
            if isinstance(state, dict) and state.get("cap") != self.cap:
                raise Refused("meter cap differs from the configured cap; record a new approval instead")
            validate_meter(state, self.cap, self.limits, tolerance=self.tolerance)
        except (ValueError, TypeError, OverflowError, RecursionError) as error:
            # Preserve the file as evidence, especially if a transport supplied
            # more than the cap in a single chunk. No automatic reset.
            if error.args == ("over_cap",):
                raise Refused("recorded bytes exceed cap; manual review required") from None
            raise Refused("invalid meter or configuration; manual review required") from None
        return state

    def _save(self):
        # Durably publish the reservation before asking the transport for bytes.
        # Avoid reusing an interrupted writer's temporary file.
        directory = os.path.dirname(os.path.abspath(self.path))
        fd, tmp = tempfile.mkstemp(prefix=".reservation-", dir=directory)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(self.state, stream, indent=1, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
            raise
        dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)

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
        if not isinstance(series, str) or not series.strip():
            raise Refused("invalid series")
        if type(pool) is not str or pool not in self.limits:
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
        allowance = expected + (expected // 20 if self.tolerance == 0.05 else int(expected * self.tolerance))
        if self.spent + allowance > self.cap:
            raise Refused("transfer could exceed the remaining allowance")
        return allowance

    def receive(self, pool, rank, series, expected, chunks, dest):
        """Stream offline byte chunks into dest under the meter. Returns the attempt record.

        Synthetic example (no network, no patient data):
            with Meter("/tmp/demo/meter.json") as m:
                rec = m.receive("AB", 1, "demo-A", 4, iter([b"ab", b"cd"]), "/tmp/demo/a.bin")
                # rec["status"] == "received", rec["received"] == 4, rec["sha256"] is set

        Behaviour:
          * The full allowance is reserved durably before any chunk is read.
          * dest + ".part" is created exclusively with owner-only mode. If it already
            exists, the transfer is refused and that file is left untouched. Only the
            file this call created (same device and inode) is ever removed.
          * Every yielded byte is counted, including a chunk that crosses the
            allowance, which is counted but not written.
          * Fewer bytes than expected (empty or truncated stream) is refused.
          * dest is published with os.link, so an existing destination is never
            overwritten.
          * Ordinary errors are recorded as "failed" with the bytes actually counted.
            KeyboardInterrupt, SystemExit and similar leave the attempt "started" and
            charged at the full reservation until resolve() is run.

        Limitations: counting starts at the chunks the caller yields. This code cannot
        cap or observe bytes a transport has already read, buffered or discarded. The
        caller must supply a trusted directory and a correct expected size. Directory
        fsync after publishing is best effort. A crash between link and the final meter
        save leaves dest in place with the attempt still charged as "started".
        """
        allowance = self.admit(pool, rank, series, expected)
        if os.path.lexists(dest):
            raise Refused("destination already exists")
        record = dict(pool=pool, rank=rank, series=series, expected=expected, received=allowance,
                      status="started", started=time.time())
        self.state["attempts"].append(record)
        self._save()  # reservation is durable before any byte arrives
        part, digest, n = dest + ".part", hashlib.sha256(), 0
        owned = None  # (st_dev, st_ino) of the .part created by this call, if any
        stream = None
        try:
            stream = iter(chunks)
            try:
                fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                             | os.O_CLOEXEC, 0o600)
            except FileExistsError:
                raise Refused("partial file already exists; left in place for its owner") from None
            try:
                st = os.fstat(fd)
                owned = (st.st_dev, st.st_ino)
                os.fchmod(fd, 0o600)  # owner-only regardless of umask
                out = os.fdopen(fd, "wb")
            except BaseException:
                os.close(fd)
                raise
            with out:
                for chunk in stream:
                    if not isinstance(chunk, (bytes, bytearray)):
                        raise TypeError("transport must yield bytes")
                    n += len(chunk)  # count before checking, so an over-limit chunk is charged
                    if n > allowance:
                        raise Refused("received more than the allowance; stopped")
                    out.write(chunk)
                    digest.update(chunk)
                if n < expected:
                    raise Refused("received fewer bytes than expected; empty or truncated stream")
                out.flush()
                os.fsync(out.fileno())
            os.link(part, dest)  # fails rather than overwriting
            record.update(status="received", sha256=digest.hexdigest(), received=n)
            try:  # best effort: make the new directory entry durable
                dfd = os.open(os.path.dirname(os.path.abspath(dest)), os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except OSError:
                pass
            return record
        except Exception as e:
            if record["status"] != "received":
                record.update(status="failed", reason=type(e).__name__[:120] or "Error", received=n)
            raise
        except BaseException:
            # Unresolved interruption: keep "started" and charge the full reservation.
            record["received"] = max(allowance, n)
            raise
        finally:
            record["ended"] = time.time()
            if owned is not None:
                try:
                    st = os.lstat(part)
                    if (st.st_dev, st.st_ino) == owned:
                        os.unlink(part)
                except OSError:
                    pass  # gone or replaced: never remove a file this call does not own
            close = getattr(stream, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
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
        if type(reason) is not str or not reason.strip():
            raise Refused("a rejection reason is required")
        hits = [a for a in self.state["attempts"]
                if a["pool"] == pool and a["rank"] == rank and a["status"] == "received"]
        if len(hits) != 1:
            raise Refused("no single received transfer with that pool and rank")
        hits[0].update(status="rejected", reason=reason.strip()[:120])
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
