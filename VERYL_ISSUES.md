# Veryl issues

Found with veryl 0.22.0-nightly (c8aa1f2 2026-10-27).

## 1. Array-typed parameter default is checked against the overridden size

An unpacked-array parameter whose size depends on another parameter cannot be overridden with a different size. The default literal is checked against the new size, and a spurious `referring_before_definition` follows.

```veryl
module Sub #(
    param N  : u32     = 2      ,
    param VCS: u32 [N] = '{1, 2},
) (
    o: output logic<32>,
) {
    assign o = VCS[0];
}
module Top (
    o: output logic<32>,
) {
    inst s: Sub #(N: 3, VCS: '{3, 1, 2}) (o);
}
```

```
mismatch_type: array literal is expected to 3 elements, but it has 2 elements
referring_before_definition: "VCS" is referred before it is defined.
```

Workaround: all per-port and per-VC tables are packed parameters (`bit<N, 8>`, `bit<N, 32>`, `bit<N, W>`) with a default written as `{8'd1 repeat N}` or `0`, and the generator passes one hex literal per table.

## 2. `veryl check` memory use on large generated sources

Each generated NoC top carries its routing tables as parameter literals (35 KB to 610 KB of Veryl per config). `veryl check` on one config peaks at 0.12 GB to 0.93 GB RSS. With all 69 configs in `src/` at once (8.6 MB of Veryl) the check exceeded the 8 GB of the machine and was killed by the OOM killer. Each config passes `veryl check` on its own.

Workaround: `src/configs/` holds 27 configs (peak 1.5 GB for `veryl check`/`veryl build`). The others are generated on demand with `python3 gen/gen.py <id>...`.

## 3. False `multiple_assignment` for assignments in a generate loop

Each generate iteration assigns different bits, but `q` is reported. Seen with veryl 0.22.1-nightly (afa36c0 2026-11-30) and 0.23.0.

```veryl
module A (
    i: input  logic<8>,
    q: output logic<8>,
) {
    for o in 0..4 :g {
        always_comb {
            for v in 0..2 {
                q[o * 2 + v] = i[o * 2 + v];
            }
        }
    }
}
```

Workaround: `#[allow(multiple_assign)]` on the outputs of `SwitchAllocator`.
