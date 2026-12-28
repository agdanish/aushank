# Fallback: Google Colab from the command line

Needs a paid balance (Pay As You Go is enough). `uv tool install google-colab-cli`, then `colab usage` and sign in once.

```bash
colab new -s patram --gpu A100                      # else --gpu L4
colab install -s patram torch==2.10.0 torchvision transformers==4.57.6 accelerate einops bitsandbytes pyarrow rapidocr onnxruntime opencv-python-headless scipy pdfplumber
colab restart-kernel -s patram
tar czf kit.tgz --exclude=.git --exclude=results . && colab upload -s patram kit.tgz /content/kit.tgz
colab exec -s patram -f serve/colab_run.py          # unpacks, then runs evaluate.py --live --backend transformers
colab download -s patram /content/kit/results/recordings.tgz recordings.tgz
colab stop -s patram
```

Every reply is saved as it arrives, so a session that ends early loses one batch at most. Run the same command again to continue.
Plan for about 300 pages on an L4, not 1,200. Put `HF_TOKEN` in Colab's secrets, never in a notebook cell.
