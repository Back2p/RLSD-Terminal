# R3 original evidence index (read-only)

Server run root: `/mnt/data/ywj/task117_v12_step3_dev40_r3_20261026`

These files were re-hashed after the CPU repair. No R3 server artifact was modified.

| Original artifact | SHA256 | Relevant fact |
|---|---|---|
| `status/DEV40_CLAIM.json` | `47f8af234ba90ff004231adbb9150860d1d1214e41b6d91ed3e91b4e8cf4a06e` | One-shot Claim consumed; execution commit `3d58883c650dce9eaccd3c88e46b5f8a03d48b4b`. |
| `status/FAILURE.json` | `021c86828e6fcc2eb9e78d494dd551acd9e9dc929ddccd08a4ae540df36e67f8` | vLLM UUID-to-int error; historical counter says 1 and is corrected by the separate erratum. |
| `run/trajectories.jsonl` | `79820fec0c2e05b62d07c461729f96093cc565d32fcf78e6c3152cd4771eeb2a` | One 26-byte `file_created` event; no canonical trajectory row. |
| `status/PREFLIGHT.json` | `637b12c8cba10f084f114f2f3e8fed3094ad54849d92993ce2150f0cdcad8a62` | Original preclaim evidence; unchanged. |

Frozen R3 config SHA256: `41c44526f305bc3dd0522de5449b3224fb1cf6105b8862c61e04d639a8efbc21`.
