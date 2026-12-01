"""R-035 の下調べ: シャラクソンヌの網（docs/deep/model.onnx）を PyTorch で学べる形に直せるかを確かめる。

    pip install torch onnx onnx2torch onnxruntime
    node scripts/deep_probe.mjs '{"out":"out/probe.json"}'
    python scripts/deep_torch.py out/probe.json --save out/model_torch.pt

onnx2torch で変換し、deep_probe.mjs が書き出した局面で onnxruntime（node）の出力と比べる。
学べるか（重みが requires_grad で、逆伝播が通るか）と、1歩の時間も測る。外のライブラリなので Actions でだけ動かす。
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("probe")
    ap.add_argument("--save")
    args = ap.parse_args()
    import numpy as np
    import onnx
    import torch
    from onnx2torch import convert

    m = onnx.load(str(ROOT / "docs/deep/model.onnx"))
    print("opset", [(o.domain, o.version) for o in m.opset_import])
    print(
        "inputs",
        [
            (i.name, [d.dim_value or d.dim_param for d in i.type.tensor_type.shape.dim])
            for i in m.graph.input
        ],
    )
    print(
        "outputs",
        [
            (o.name, [d.dim_value or d.dim_param for d in o.type.tensor_type.shape.dim])
            for o in m.graph.output
        ],
    )
    print(
        "initializers",
        len(m.graph.initializer),
        "dtypes",
        sorted({i.data_type for i in m.graph.initializer}),
    )
    ops = {}
    for n in m.graph.node:
        ops[n.op_type] = ops.get(n.op_type, 0) + 1
    print("ops", ops)
    net = convert(m).float()
    n_params = sum(p.numel() for p in net.parameters())
    print("torch params", n_params, "buffers", sum(b.numel() for b in net.buffers()))
    probe = json.loads(Path(args.probe).read_text(encoding="utf-8"))
    print("valueMap", probe["valueMap"])
    worst_p = worst_v = 0.0
    for p in probe["positions"]:
        t = p["t"]
        x = (
            torch.tensor(p["tokens"], dtype=torch.float32).view(1, t, 88),
            torch.tensor(p["coords"], dtype=torch.int32).view(1, t, 2),
            torch.tensor([p["nTokens"]], dtype=torch.int32),
            torch.tensor(p["globals"], dtype=torch.float32).view(1, 60),
        )
        with torch.no_grad():
            pol, val = net(*x)
        worst_p = max(worst_p, float((pol.flatten() - torch.tensor(p["policy"])).abs().max()))
        worst_v = max(worst_v, float((val.flatten() - torch.tensor(p["value"])).abs().max()))
    print(f"max |torch - ort|: policy {worst_p:.2e} value {worst_v:.2e}")
    # 学べるか: 重みの数と、適当な目標での1歩
    params = [q for q in net.parameters() if q.dtype.is_floating_point]
    print("trainable tensors", len(params), "elements", sum(q.numel() for q in params))
    if not params:  # 重みが定数（buffer）になっているときは、学べる形に直す必要がある
        print("NO TRAINABLE PARAMETERS")
    p = probe["positions"][0]
    t, B = p["t"], 64
    x = (
        torch.tensor(p["tokens"], dtype=torch.float32).view(1, t, 88).repeat(B, 1, 1),
        torch.tensor(p["coords"], dtype=torch.int32).view(1, t, 2).repeat(B, 1, 1),
        torch.tensor([p["nTokens"]] * B, dtype=torch.int32),
        torch.tensor(p["globals"], dtype=torch.float32).view(1, 60).repeat(B, 1),
    )
    if params:
        opt = torch.optim.SGD(params, lr=1e-4)
        for k in range(3):
            t0 = time.time()
            pol, val = net(*x)
            loss = pol.float().pow(2).mean() + val.float().pow(2).mean()
            opt.zero_grad()
            loss.backward()
            g = sum(float(q.grad.abs().sum()) for q in params if q.grad is not None)
            opt.step()
            print(f"step {k}: batch {B} x {t} tokens {time.time() - t0:.2f}s grad|sum| {g:.3e}")
    if args.save:
        torch.save(net, args.save)
        print("saved", args.save, Path(args.save).stat().st_size)
    np.set_printoptions(precision=3)


if __name__ == "__main__":
    main()
