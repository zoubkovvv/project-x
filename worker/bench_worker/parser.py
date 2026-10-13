"""Parse human-readable OpenSSL 3.x summary tables without relying on progress lines."""
import math
import re

def parse_openssl_output(algorithm: str, stdout: str) -> dict | None:
    if algorithm.startswith("rsa") or algorithm == "ecdsap256":
        for line in reversed(stdout.splitlines()):
            normalized = line.lower()
            if algorithm.startswith("rsa"):
                if not re.search(r"rsa\s+" + algorithm[3:] + r"\s+bits", normalized):
                    continue
            elif "ecdsa" not in normalized or not any(x in normalized for x in ("nistp256", "prime256v1")):
                continue
            tokens = line.split()
            try:
                sign, verify = map(float, tokens[-2:])
                if not all(math.isfinite(x) and x >= 0 for x in (sign, verify)):
                    continue
                return {"unit": "ops/s", "sign_per_second": sign, "verify_per_second": verify}
            except ValueError:
                continue
        return None

    sizes = []
    for line in stdout.splitlines():
        # OpenSSL 3.5 with -multi can omit the human table header, while
        # retaining the child +H header. Use its sizes, never its child rates.
        header = re.search(r"\+H:([0-9:]+)", line)
        if header:
            sizes = header[1].split(":")
        if line.strip().startswith("type"):
            sizes = re.findall(r"(\d+)\s+bytes", line)
        tokens = line.split()
        if not sizes or not tokens or tokens[0].lower() != algorithm:
            continue
        if len(tokens[1:]) != len(sizes):
            continue
        throughput = {}
        for size, token in zip(sizes, tokens[1:]):
            match = re.fullmatch(r"(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)([kKMG]?)", token)
            if not match:
                break
            value = float(match[1]) * {"": 0.001, "k": 1, "K": 1, "M": 1000, "G": 1000000}[match[2]]
            if not math.isfinite(value):
                break
            throughput[size] = value
        else:
            return {"unit": "kB/s", "throughput": throughput}
    return None
