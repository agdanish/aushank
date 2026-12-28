"""Refuse private data, secrets and unlisted pictures. Runs before every commit (tools/install_hooks.sh) and before publishing.

python tools/private_scan.py            scans what is staged
python tools/private_scan.py FILES...   scans the named files"""
import gzip
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
RULES = {
    "PAN or GSTIN": r"(?<![A-Z0-9])(?:\d{2})?[A-Z]{3}[ABCFGHJLPT][A-Z](?!0000)\d{4}[A-Z](?:[1-9A-Z]Z[0-9A-Z])?(?![A-Z0-9])",      # serial 0000 is never issued: our invented numbers
    "IFSC": r"\b(?!EXAM)[A-Z]{4}0[A-Z0-9]{6}\b",
    "bank account": r"(?i)\ba/?c\s*(?:no\.?)?\s*[:.-]?\s*\d{9,18}",
    "Aadhaar-like number": r"(?<!\d)[2-9]\d{3}[ -]\d{4}[ -]\d{4}(?!\d)",
    "GSTIN with blanks": r"(?<![A-Z0-9])\d{2}[ -][A-Z]{3}[ABCFGHJLPT][A-Z][ -]?(?!0000)\d{4}[ -]?[A-Z][ -]?[1-9A-Z][ -]?Z[ -]?[0-9A-Z](?![A-Z0-9])",
    "token": r"\bhf_[A-Za-z0-9]{20,}|JL_API_KEY\s*=\s*\S+|HF_TOKEN\s*=\s*hf_\S+",
}
PHONE = r"(?<![\dA-Za-z./-])(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?![\dA-Za-z.])"
REPLIES = {"landline number": r"(?<![\dA-Za-z./-])0\d{2,4}-\d{6,8}(?!\d)", "e-mail address": r"(?i)(?<![\w.])[\w.+-]+@[a-z0-9-]+\.(?:com|in|net|org|co)\b",
           "UPI address": r"(?i)\b[\w.-]{3,}@(?:ok\w{3,}|ybl|ibl|axl|paytm|upi|sbi|icici|hdfcbank|apl)\b", "drug licence": r"(?i)\bd\.\s?l\.?\s*(?:no\.?)?\s*[:.-]\s*[\w/-]*\d{3,}"}
KNOWN = {"2019-1000-1000",      # read on an invented page of the V3 test (v3data/recordings/v3-locked.jsonl)
         "ZZZZ0001234", "A/c No 123456789012", "2345 6789 0123",      # invented examples in tests/test_v2_gate.py: no bank has the code ZZZZ
         "TACLB1011A",                                   # one batch number in the official list of May 2022 (Associated Biotech). It only has the form of a PAN
         "2029 3004 1051", "7822188934", "7822188938", "7822188933"}                 # read on two invented test bills: the year of an expiry with the HSN code and the price after it, and a batch number (results/recordings/synthetic-test.jsonl)
IMAGES = {".jpg", ".jpeg", ".png", ".pdf", ".webp", ".parquet", ".zip", ".tgz"}
ALLOWED_IMAGES = ("app/samples/", "docs/figures/", "data/sample/", "data/phone_kit/", "v3data/challenge-development/images/")      # every one of them invented
SKIP = ("tests/test_privacy.py", "internal/research/", "tools/private_scan.py", "src/aushank/privacy.py")      # they hold patterns or invented examples; internal/ is never published


def check(files: list[str], root: pathlib.Path | None = None, everywhere: bool = False) -> list[str]:
    """``everywhere``: the rules for replies hold for every folder with data, as tools/publish.py wants it for the public copy."""
    bad, root = [], root or ROOT
    for f in filter(None, files):
        p, f = root / f, pathlib.Path(f).as_posix()                                         # the lists above are written with "/"
        if f.startswith(SKIP) or not p.is_file():
            continue
        if p.suffix.lower() in IMAGES:
            if not f.startswith(ALLOWED_IMAGES):
                bad.append(f"{f}: picture or archive outside {ALLOWED_IMAGES}")
            continue
        if p.suffix.lower() in {".ttf", ".otf"}:
            continue
        raw = p.read_bytes()
        text = (gzip.decompress(raw) if p.suffix == ".gz" else raw).decode("utf-8", "ignore")
        bad += [f"{f}: {k}: {m[0][:4]}..." for k, rx in RULES.items() if (m := next((x for x in re.finditer(rx, text) if x[0] not in KNOWN), None))]
        if f.startswith(("results/", "data/", *(("v2/", "v3data/", "product/", "app/samples/") if everywhere else ()))) and "registry" not in f:                       # batch numbers can look like phone numbers, so this rule is limited to replies. The seed of an invented page is ten digits long too
            bad += [f"{f}: {k}: {m[0][:4]}..." for k, rx in REPLIES.items() if (m := re.search(rx, text))]
            hits = [m[0] for m in re.finditer(PHONE, text) if m[0] not in KNOWN and not re.search(r"batch[^{}]{0,40}$|\"seed\": $", text[max(0, m.start() - 60):m.start()])]
            bad += [f"{f}: possible phone number: {h[:4]}... ({len(hits)} in this file)" for h in hits[:3]]
    return bad


if __name__ == "__main__":
    names = sys.argv[1:] or subprocess.run(["git", "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR"], capture_output=True, check=True, cwd=ROOT).stdout.decode("utf-8", "surrogateescape").split("\0")      # -z: without it git puts names with other letters in quotes, and they would be passed over
    found = check(names)
    sys.exit("PRIVATE DATA OR SECRET\n" + "\n".join(found) if found else 0)
