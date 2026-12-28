Aushank. Copyright 2026 the Aushank contributors. Licensed under the Apache License, Version 2.0.

Failed-batch data. Source: CDSCO / FSSAI, compiled by blacklisted.co.in (https://blacklisted.co.in/data), CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Changes: codes were normalised for matching, and one of our two files leaves out batches that have expired.
October and November 2026: facts from the government tables, read from the copies at medicaldialogues.in named in each row of data/registry/late_2026.csv.
Real distributor bills used for testing: "Real Indian Pharmacy Invoices" by rajdeepsingh67 on Hugging Face, from the "Medical Bills Dataset" by dhruvasingh on Kaggle, exported from the Roboflow Universe project "docparse" (otb-lu8tk), CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Changes: masked before use. No page image is redistributed.
Scoring rule and recorded leaderboard answers for that set: rajdeepsingh67/dawasaathi-reader-4b, Apache 2.0. src/aushank/bench.py follows its scorer (bills_eval.py, real_eval.py, pipeline.py).
Supplementary outside check: "Indian GST Invoices" by the Hugging Face user Divya52, https://huggingface.co/datasets/Divya52/indian-gst-invoices, revision fece40b9a96ac3949934fc05c714853a5283d730, CC BY 4.0. Synthetic: firms and tax numbers are invented. We used 28 pages; which ones, with their labels, stands in results/external/gst_sample.json. The pictures are not redistributed. The recorded replies hold the text of those pages.

Second public check: CORD v2, Park et al. 2019, "CORD: A Consolidated Receipt Dataset for Post-OCR Parsing", CC BY 4.0, from naver-clova-ix/cord-v2 on Hugging Face. Not redistributed.
Codes read by Patram 1.5 for other hackathon teams (data/public_readings): from github.com/tradersirin-hash/jaanch (MIT), Vishy-MK/gst-bill-trust (MIT), Vaaibhavarora25/pramaan-patram (MIT), GowthamRam2000/pakka, priyansh-narang2308/satyapan, Adda2003/patram-shield, Avi36005/Pramaan, Prasannaverse13/uraikal and yablokolabs/pramaan (Apache 2.0). Changes: only codes were taken, reduced to edit steps and probabilities.
Patram 1.5 7B: BharatGen, Apache 2.0. Not redistributed here.
RapidOCR and PP-OCR models: Apache 2.0.
Fonts in src/aushank/synth/_fonts (Lato, Crimson Text, Courier Prime, Kalam, Poppins): SIL Open Font License 1.1, from github.com/google/fonts.
This project is not connected with goodorevil/aushank on GitHub, a medicine information site that has the same name.

## Fonts and icons of the app

Inter (Copyright 2020 The Inter Project Authors) and IBM Plex Mono (Copyright 2017 IBM Corp., reserved font name "Plex"), both SIL Open Font License 1.1, unchanged Latin subsets as distributed by Fontsource, in `app/assets/`. Icons in `app/index.html`: Lucide, ISC License, in part from Feather, MIT License. All licence texts: `app/assets/LICENSES.txt`.

Start programs in `programs/`: our own code, compiled with Go 1.27.5. They hold parts of the Go standard library and runtime, under this licence:

```
Copyright 2009 The Go Authors.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.
   * Neither the name of Google LLC nor the names of its
contributors may be used to endorse or promote products derived from
this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
