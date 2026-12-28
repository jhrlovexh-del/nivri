from nivri.series_lab import investigate


def trace(slope, shift=0, fault=None):
    lines = ["index,trend,offset,noise"]
    for i in range(1, 26):
        noise = (i * i * 13 + shift * i) % 31
        trend = slope * i + shift + (1 if i == fault else 0)
        lines.append(f"{i},{trend},{trend - noise},{noise}")
    return ("\n".join(lines) + "\n").encode()


def test_find_shared_fault_before_trial():
    dev, contrast = trace(3), trace(7, 43)
    normal = investigate(dev, trace(11, 85), counterexample=contrast)
    fault = investigate(dev, trace(11, 85, 12), counterexample=contrast)
    assert normal["decision"] == "review"
    assert normal["version"] == fault["version"]
    assert fault["decision"] == "stop"
    assert fault["failures"][0]["row"] == 13
    assert normal["challenge"]["missed_before"] > normal["challenge"]["missed_after"]
    assert normal["challenge"]["repairs"]


def test_whole_trace_offset_remains_unresolved():
    dev, contrast = trace(3), trace(7, 43)
    # A constant shift of the entire trend and its derived offset leaves no local discontinuity.
    data = trace(11, 85).decode().splitlines()
    for i in range(1, len(data)):
        t, x, z, n = map(int, data[i].split(","))
        data[i] = f"{t},{x + 1},{z + 1},{n}"
    report = investigate(dev, "\n".join(data).encode(), counterexample=contrast)
    assert report["decision"] == "review"
    assert report["challenge"]["scope"] == "single observation"


def test_product_and_arbitrary_order():
    from nivri.series_challenge import alternatives

    def batch(seed):
        total = seed
        rows = []
        for i in range(24):
            a, b = (i * seed) % 13, (i * i + seed) % 11
            total += 3 - 0.25 * a * b
            rows.append([a, b, total, total - 2 * i])
        return rows

    law = alternatives(batch(7), [[2, 3, 1]], batch(5))[0]
    assert law["product"] == [0, 1]
    assert abs(law["slope"] + 0.25) < 1e-9
    # Periodic increments need more than a single preceding difference.
    motion = [[i % 3, (i % 3) + i * i] for i in range(22)]
    fit = alternatives(motion, [[0, 1, 1]], None)[0]
    assert len(fit["weights"]) == 2


def test_reject_law_when_another_batch_disagrees():
    from nivri.series_challenge import alternatives

    rows = [[i, i**2] for i in range(20)]
    invalid = rows[:-1] + [[11, 9]]
    assert not alternatives(rows, [[0, 1, 1]], invalid)
