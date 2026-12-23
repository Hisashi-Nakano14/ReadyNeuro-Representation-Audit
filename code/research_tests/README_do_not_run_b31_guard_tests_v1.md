# 旧 b31 の guard test を実行しないこと（v1）

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext2_feasibility_v1.md` の T8-2）。test の file は変えていません。

## 実行しない test

| file | 理由 |
|---|---|
| `test_b31_13ckpt.py` | `test_guards_refuse_without_flags` が、凍結済みの b31 の script の `summarize` を実際に動かし、`artifacts/b31_13ckpt/summary_v1.json` を書き換える |
| `test_b31_13ckpt_v2.py` | 同じ名前の test が、同じ file を書き換える |
| `test_b31_causal_design.py` | `test_completeness_gate_complete_when_erasure_works_and_naive_method_is_chance` が、`artifacts/b31_synthetic_naive_completeness_record_v1.txt` を書く |
| `test_b31_13ckpt_guards_v3.py` | 同じ b31 の 13 checkpoint の guard を扱う。書き込みのおそれがあるので、同じく実行しない |

## 理由

- これらの test は、tag と重みがまだなかった時点（2026-11-29〜30）に、「guard が拒否する」ことを前提に書かれています。tag と重みがそろった今は guard が通るため、実際の artifacts を書き換えます。
- 2026-12-08 に一度実行してしまい、2 つの file が書き換えられました（最後には commit の内容と byte 単位で同じに戻った。`artifacts/ext1_analysis_code_amendment_v4.md` の 10 章）。
- **pytest の全体の実行（`pytest research_tests/`）もしないでください。** 上の file が含まれます。test を実行するときは、file か test を名前で指定してください。
- test は凍結済みの記録なので、変えていません。直す場合は、新しい版の test を別の file として作ります。
