## Normalized Inference Time (NIM) Modeling

This directory contains code, data, and trained linear regression model to generate normalized inference time metric.

To generate NIM values for your data (must be in per-sample metric format, referred to as `combined_stats.json` on SWE-Effi blog), adjust accordingly and use `calc_adjusted_gpu_time.py` script. It will use the pre-trained `time_lr_model_r2_079_515.pkl` linear regression model found in this directory.