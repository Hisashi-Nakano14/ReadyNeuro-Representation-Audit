# EXT2 pilot：本人の決定の記録 v1

- 記録日: 2026-12-08（CC。指示書 `CC_instruction_ext2_pilot_v1.md` の A2-1）
- 出所: 本人が指示書 `CC_instruction_ext2_pilot_v1.md`（写し `artifacts/CC_instruction_ext2_pilot_v1.md`）を CC に渡した。指示書の 2 章により、渡した時点で次の表は承認済みとして扱う。
- 前提: feasibility の判定は `GO_TO_PILOT`（経路 A。tag `ext2-feasibility-v1`、4f7875f）。本人が pilot に進むと決めた。

| 項目 | 決定 |
|---|---|
| pilot | 進む |
| 経路 | A(raw から作り直す) |
| 水準 | 剛体(既存)と affine。非線形、7 自由度、9 自由度は入れない |
| affine の space 名 | `MNI152NLin2009cAsym_affine`。`MNI` 単独の名前を使わない |
| pilot の対象 | ext1 の 9 study から 1 人ずつ、計 9 人 |
| 並列数 | pilot は 8 並列。本番の値は、pilot の実測を見て決める |
| hcpya の重み | seed43 と seed44 も取得し、sha256 を固定する。解析に入れるかは事前登録で決める |
| 解析 cohort、ds007857、密な baseline の定義 | 事前登録で決める。この指示書では決めない |

（表は指示書 2 章の表を文言を変えずに写した。）

## この記録で決めていないこと

- 本番（648 人）に進むかどうか、本番の並列数と memory の上限。pilot の結果を見て本人が決める。
- 事前登録の内容（F が pilot の結果を見てから書く）。
