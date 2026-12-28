# When each test was frozen

**What you can check here, and what you cannot.** Each freeze is a file with SHA-256 fingerprints of the protocol, the code and the settings. `python reproduce.py` compares every file of this copy with them.
When a freeze was made can only be shown from the history of our private repository. This public copy has one commit, so it proves nothing about time. The commit ids below come from the private log.

Times are commit times in UTC, 2026. IST is 5 hours 30 minutes later.

| Freeze | Lock file | SHA-256 of the lock file | Commit | Time (UTC) | What had not happened yet |
|---|---|---|---|---|---|
| V1: code, settings, labels, list, test plan | `LOCKS.json` | `46f4ff13bcd8bb7f6da8290f4438d3b0c2809bc92c73ab5d5143b24b2a74a42e` | `79719eb3afff954aee2b9e74919c4eddb886eb6f` (tag `freeze-v1`) | 26 Dec 14:46:45 | Patram had read no test page. Plain OCR and Claude had read the masked blind bills on 25 December, to draft the labels ([errata](ERRATA.md), section 4) |
| V2: protocol, scripts, the V1 method | `docs/rigour/V2_LOCKS.json` | `ebcc0d04818d09412f2d0e1d2603a5d6280b55e6b423800f240b9d984526b8e4` | `8e4c69e061986b31303980ab1e63bcc516a5dd95` | 26 Dec 20:13:59 | no V2 page had been opened |
| V3: protocol, code, scorer | `docs/v3/V3_LOCKS.json` | `2250466af048b8fe483eca094d5fc4b0fd0b9d91338aa7ce0c8385dbf41ee32f` | `1ecb14542fdf976c179905dc0d7c2f1e3b30ea2c` | 27 Dec 02:13:21 | Patram had read no locked page. What a rehearsal touched stands in the [protocol](v3/V3_PROTOCOL.md) |
| Photographs of printed sheets, never run ([why](v3/PRINT_AMENDMENT.md)) | `docs/v3/PRINT_LOCKS.json` | `0ccd1550508961015ba80204981297e6074779577f79031e410f25443d41e01c` | `e1e8d9692c3ece7ca9666e4fe9e09fc34c7196a0` | 27 Dec 02:20:54 | no photograph had come. None ever did |
| V2 privacy gate: which pages may be used | `results/rigour/v2_gate.json` | `d37eed5611f288cdf1daf8a0989190b28943a966229f701a116537f90e632ada` | `5e70aa7221ba31e54e335fbb53376660b6cc55df` | 27 Dec 04:03:19 | Patram had read no V2 page |
| Robustness: worse pictures | `docs/v3/ROBUST_LOCKS.json` | `2e3f638cc6a6cf01a6843f33e921bf3f1b863f46e7d75613894f5dbcd908b7f8` | `738742d46bc77636138052781df216b75bb9c845` | 27 Dec 04:31:26 | neither Patram nor OCR had read one of its pictures |
| Timing test, first form, replaced | `docs/v3/WORKFLOW_LOCKS.json` | `fb061777ec1e4ab3720bb3c00ea7ff8985cf46be80ed71d3ce1e24f0ceca434d` | `479b585baf804ba0873758f48abd09d56e0f2a0a` | 27 Dec 05:36:12 | no person had seen one of its bills |
| Timing test, simple system, replaced | `docs/v3/WORKFLOW_SIMPLE_LOCKS.json` | `2d4e67307025a061682342db1a3efc6607e17f12e4e00153ba9c8d285ac34c7a` | `7545f4b2c74f76836a3c0fe6d51b7a8a854033b8` | 27 Dec 06:14:38 | the same |
| Comparison of the systems on V2 | `docs/rigour/V2_COMPARISON_LOCKS.json` | `5b32cc474af7b7e733deb8c1d0a538971aa6989494888e50a927aa3060f4acee` | `2325ce0e2899ae5759745d0f0373d9ba0dc8e11f` | 27 Dec 06:42:58 | Patram had read no V2 page, no typed label had come. The first reading job began at 06:43:21 |
| Timing test, the form that is used | `docs/v3/WORKFLOW_READY_LOCKS.json` | `476c3f7acbdcb47f8d572fe0cc38f041ea095e80321572e6792680fe309926ab` | the same commit | 27 Dec 06:42:58 | no person had seen one of its bills |
| **Main test: Aushank, Patram and OCR on new invented bills** | `docs/v3/ELIGIBLE_LOCKS.json` | `b2e55f9ba68824d87e18ef5a08f117717fbc342f0aa09fba19a450effe0544b4` | `2e992f9227d2a2284c7fbb6e1139c4da2217ee77` | 27 Dec 19:32:22 | no page had been scored and nobody had looked at a reply. Patram had read the 120 locked and 172 of the 220 reserved pages: the replies lay unopened, because the pages belong to V3's test, frozen earlier |

Written down before its result, without a lock file:

| What | File | Commit | Time (UTC) |
|---|---|---|---|
| The fault of V3 and its scorer, and how the confirmation is scored now | [V3_ERRATA.md](v3/V3_ERRATA.md) | `298387c7ea631ebace0f417246615fa92af499bb`, corrected twice later the same day | 27 Dec 05:58:37 |
| What V4 had to show | [ENTRY_CRITERIA.md](v4/ENTRY_CRITERIA.md) | `5c1b56812809610c377ae4f3d306efa8bd952b97` | 27 Dec 06:03:40 |

One commit is misnamed: `8b446f7` is titled as the freeze of the test on photographs and holds no lock file. The freeze is the commit after it, `e1e8d96`.

**Files of a freeze that differ here.** Real bills that did not pass our privacy check are taken out of lists, labels and results, and a few texts named notes of the private repository. For each such file `results/public_filter.json` holds the fingerprint
before and after. `reproduce.py` accepts a file only if the first is the one of the freeze and the second is the file that lies here. The code of the frozen systems and scorers is byte for byte the frozen one.

**Times in the documents of the evening of 27 December.** Several headings carried a time that was estimated and up to 35 minutes later than the commit that holds them. They were set to the times of the commits on the same night, 23:32 IST. The order of events was never in doubt: it is that of the commits. Entries of a private note, which is not public, begin with the time of the machine; a second time inside an entry may be an estimate.
