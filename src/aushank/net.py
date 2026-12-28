"""Downloads that survive a bad line. Tries again, goes on where it stopped, checks the published sha256, and knows a second address.

The file stays in memory unless the caller writes it: the original bills print private details and must not lie on a disk.
"""
from __future__ import annotations

import hashlib
import http.client
import sys
import time
import urllib.error
import urllib.request

HF, COPY = "https://huggingface.co/", "https://hf-mirror.com/"      # a public copy of Hugging Face. Asked only for files whose sha256 we know from the original


class DownloadError(RuntimeError):
    """Every address and every try failed. The text says what a person can do."""


def get(url: str, sha256: str = "", tries: int = 6, timeout: float = 60, wait: float = 2.0, more: tuple[str, ...] = ()) -> bytes:
    places = [url, *more] + ([url.replace(HF, COPY)] if sha256 and url.startswith(HF) else [])
    got, why = bytearray(), []
    for n in range(tries):
        place = places[(n // 2) % len(places)]                       # two tries at one address, then the next one
        try:
            head = {"User-Agent": "Mozilla/5.0 (aushank research script)", **({"Range": f"bytes={len(got)}-"} if got else {})}
            with urllib.request.urlopen(urllib.request.Request(place, headers=head), timeout=timeout) as r:
                if got and r.status != 206:
                    got.clear()                                      # this server starts again from the beginning
                due = len(got) + int(r.headers.get("Content-Length") or 0)
                while part := r.read(1 << 20):
                    got += part
            if due > len(got):
                raise OSError(f"the line broke after {len(got)} of {due} bytes")
            if sha256 and hashlib.sha256(got).hexdigest() != sha256:
                got.clear()
                raise OSError("the file is not the published one (sha256 differs)")
            return bytes(got)
        except urllib.error.HTTPError as e:
            why.append(f"HTTP {e.code}")
            if e.code == 416 or e.code in (401, 403, 404, 410):
                got.clear()
                if e.code != 416 and place == places[-1] and n >= 2 * len(places) - 2:
                    break
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            why.append(str(getattr(e, "reason", e))[:90])
        if n < tries - 1:
            print(f"download: {why[-1]}. Trying again ({n + 2} of {tries}).", file=sys.stderr)
            time.sleep(min(30.0, wait * 2 ** n))
    raise DownloadError(f"could not download {url.split('?')[0]} after {len(why)} tries ({'; '.join(dict.fromkeys(why))}). Try another network, for example the phone's, and run the same command again.")
