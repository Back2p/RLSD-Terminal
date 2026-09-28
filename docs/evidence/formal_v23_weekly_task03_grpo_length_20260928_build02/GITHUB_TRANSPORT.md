# TASK03 build02 GitHub transport note

This directory freezes the model-free TASK03 premodel package generated on
`lh4090-node031`. The server-side `SHA256SUMS` covers the exact runtime files.

GitHub's connected file-write path accepts UTF-8 text only. Therefore the
server's binary Parquet file is represented here as
`data/task03_train_seed17_schedule20001_20020.parquet.base64`. It is an
encoding-only transport representation, not a changed dataset.

Reconstruction contract:
1. Base64-decode the sidecar to
   `data/task03_train_seed17_schedule20001_20020.parquet`.
2. Require 96,411 bytes and SHA256
   `99041292f6e9bf0ad17396114847a38e73f39341fd227076ef6d1f151aff5635`.
3. Run the package `SHA256SUMS` check after reconstruction.

The committed UTF-8 source files are reverse-fetched and byte-compared with
the server package. The Parquet sidecar is reverse-fetched and compared with
the local base64 encoding of the server file; the decoded-file SHA above is
also the original server manifest hash. No model activity is authorized by
this package commit.
