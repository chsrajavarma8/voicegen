"""Piper (VITS, ONNX) engine with reproducible, seeded noise.

Piper voice graphs sample their noise with ``RandomNormalLike`` nodes, which
onnxruntime seeds randomly, so the same text gives slightly different audio on
every call. To give every voice a real fixed seed, the graph is rewritten
*in memory* at load time (model weights are not touched, files on disk are not
modified): each ``RandomNormalLike`` node is replaced by a deterministic
standard-normal generator driven by an extra int64 graph input ``ovs_seed``.

The generator is an integer hash of (element index, seed) followed by a
Box-Muller transform, built only from opset-15 operators that onnxruntime runs
on CPU.

Multi-speaker models pick a speaker by looking up one row of a learned speaker
embedding table (``Gather(emb_g.weight, sid)``). For Voice Studio's speaker
blending, that lookup is replaced by ``MatMul(ovs_spk_mix, emb_g.weight)`` where
``ovs_spk_mix`` is a [1, num_speakers] weight vector. A one-hot vector gives
exactly the original speaker; mixed weights interpolate between the learned
speaker embeddings, producing a new in-between voice. This is a real model
input, not an audio effect.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnx
import onnxruntime
from onnx import TensorProto, helper, numpy_helper

from ..logging_setup import get_logger

log = get_logger("piper")

SEED_INPUT = "ovs_seed"
MIX_INPUT = "ovs_spk_mix"
_MOD = 2147483647  # 2^31 - 1


def _const(name: str, value, dtype) -> onnx.NodeProto:
    arr = np.array(value, dtype=dtype)
    return helper.make_node("Constant", [], [name], value=numpy_helper.from_array(arr, name + "_v"))


def _uniform_nodes(p: str, idx: str, salt: int, out: str) -> list[onnx.NodeProto]:
    """u in (0,1) from int64 index tensor `idx` and the seed input.

    h0 = (idx * A + seed * B + salt) mod M
    h1 = (h0 * h0 + C) mod M        (squaring makes the hash non-linear)
    h2 = (h1 * h1 + D) mod M
    u  = (h2 + 1) / (M + 1)
    All products stay below 2^62, so int64 never overflows.
    """
    n = []
    n.append(_const(p + "A", [48271], np.int64))
    n.append(_const(p + "B", [69621], np.int64))
    n.append(_const(p + "S", [salt], np.int64))
    n.append(_const(p + "C", [1013904223 % _MOD], np.int64))
    n.append(_const(p + "D", [1664525], np.int64))
    n.append(_const(p + "M", [_MOD], np.int64))
    n.append(_const(p + "Mf", [float(_MOD) + 1.0], np.float32))
    n.append(_const(p + "one_f", [1.0], np.float32))
    n.append(helper.make_node("Mul", [idx, p + "A"], [p + "ia"]))
    n.append(helper.make_node("Mul", [SEED_INPUT, p + "B"], [p + "sb"]))
    n.append(helper.make_node("Mod", [p + "sb", p + "M"], [p + "sbm"], fmod=0))
    n.append(helper.make_node("Add", [p + "ia", p + "sbm"], [p + "h0a"]))
    n.append(helper.make_node("Add", [p + "h0a", p + "S"], [p + "h0b"]))
    n.append(helper.make_node("Mod", [p + "h0b", p + "M"], [p + "h0"], fmod=0))
    n.append(helper.make_node("Mul", [p + "h0", p + "h0"], [p + "h1a"]))
    n.append(helper.make_node("Add", [p + "h1a", p + "C"], [p + "h1b"]))
    n.append(helper.make_node("Mod", [p + "h1b", p + "M"], [p + "h1"], fmod=0))
    n.append(helper.make_node("Mul", [p + "h1", p + "h1"], [p + "h2a"]))
    n.append(helper.make_node("Add", [p + "h2a", p + "D"], [p + "h2b"]))
    n.append(helper.make_node("Mod", [p + "h2b", p + "M"], [p + "h2"], fmod=0))
    n.append(helper.make_node("Cast", [p + "h2"], [p + "h2f"], to=TensorProto.FLOAT))
    n.append(helper.make_node("Add", [p + "h2f", p + "one_f"], [p + "h2f1"]))
    n.append(helper.make_node("Div", [p + "h2f1", p + "Mf"], [out]))
    return n


def _seeded_normal_like(node: onnx.NodeProto, k: int) -> list[onnx.NodeProto]:
    x, out = node.input[0], node.output[0]
    p = f"/ovs_rng{k}/"
    n: list[onnx.NodeProto] = []
    n.append(helper.make_node("Shape", [x], [p + "shape"]))
    n.append(helper.make_node("Size", [x], [p + "size"]))
    n.append(_const(p + "one_dim", [1], np.int64))
    n.append(helper.make_node("Reshape", [p + "size", p + "one_dim"], [p + "size1"]))
    n.append(
        helper.make_node(
            "ConstantOfShape", [p + "size1"], [p + "ones"],
            value=numpy_helper.from_array(np.array([1], dtype=np.int64), p + "ones_v"),
        )
    )
    n.append(_const(p + "axis0", 0, np.int64))
    n.append(helper.make_node("CumSum", [p + "ones", p + "axis0"], [p + "idx"]))
    n += _uniform_nodes(p + "u1/", p + "idx", 7919 * (k + 1), p + "u1")
    n += _uniform_nodes(p + "u2/", p + "idx", 104729 * (k + 1) + 17, p + "u2")
    # Box-Muller: z = sqrt(-2 ln u1) * cos(2 pi u2)
    n.append(_const(p + "m2", [-2.0], np.float32))
    n.append(_const(p + "twopi", [2.0 * math.pi], np.float32))
    n.append(helper.make_node("Log", [p + "u1"], [p + "lnu"]))
    n.append(helper.make_node("Mul", [p + "lnu", p + "m2"], [p + "r2"]))
    n.append(helper.make_node("Sqrt", [p + "r2"], [p + "r"]))
    n.append(helper.make_node("Mul", [p + "u2", p + "twopi"], [p + "th"]))
    n.append(helper.make_node("Cos", [p + "th"], [p + "c"]))
    n.append(helper.make_node("Mul", [p + "r", p + "c"], [p + "zflat"]))
    n.append(helper.make_node("Reshape", [p + "zflat", p + "shape"], [out]))
    return n


def patch_seeded_noise(model: onnx.ModelProto) -> int:
    """Replace RandomNormalLike nodes with the seeded generator. Returns count."""
    g = model.graph
    if any(i.name == SEED_INPUT for i in g.input):
        return 0
    new_nodes: list[onnx.NodeProto] = []
    count = 0
    for node in g.node:
        if node.op_type == "RandomNormalLike":
            dtype = next((a.i for a in node.attribute if a.name == "dtype"), TensorProto.FLOAT)
            if dtype != TensorProto.FLOAT:
                raise ValueError("Only float32 RandomNormalLike is supported")
            new_nodes += _seeded_normal_like(node, count)
            count += 1
        else:
            new_nodes.append(node)
    if count:
        del g.node[:]
        g.node.extend(new_nodes)
        g.input.append(helper.make_tensor_value_info(SEED_INPUT, TensorProto.INT64, [1]))
    return count


def patch_speaker_mix(model: onnx.ModelProto) -> int:
    """Replace the speaker-id embedding lookup by a weighted sum. Returns the number of speakers (0 = not patched)."""
    g = model.graph
    inputs = {i.name for i in g.input}
    if MIX_INPUT in inputs or "sid" not in inputs:
        return 0
    inits = {i.name: i for i in g.initializer}
    users = [n for n in g.node if "sid" in n.input]
    if len(users) != 1 or users[0].op_type != "Gather" or users[0].input[0] not in inits:
        log.warning("Speaker mixing unavailable: unexpected graph around 'sid'")
        return 0
    gather = users[0]
    table = inits[gather.input[0]]
    if len(table.dims) != 2:
        return 0
    n_spk = int(table.dims[0])
    matmul = helper.make_node("MatMul", [MIX_INPUT, gather.input[0]], list(gather.output), name="/ovs_spk_mix/MatMul")
    nodes = [matmul if n is gather else n for n in g.node]
    del g.node[:]
    g.node.extend(nodes)
    keep = [i for i in g.input if i.name != "sid"]
    del g.input[:]
    g.input.extend(keep)
    g.input.append(helper.make_tensor_value_info(MIX_INPUT, TensorProto.FLOAT, [1, n_spk]))
    return n_spk


def duration_submodel(model: onnx.ModelProto) -> onnx.ModelProto:
    """The part of a Piper (VITS) graph that predicts per-phoneme durations, before length_scale is applied.

    Piper computes ``frames = ceil(exp(logw) * mask * length_scale)`` per phoneme and the decoder produces
    exactly ``hop`` samples per frame, so these raw durations predict the output length for any length_scale.
    """
    g = model.graph
    prod = {o: n for n in g.node for o in n.output}
    ceil = next(n for n in g.node if n.op_type == "Ceil")
    mul = prod[ceil.input[0]]

    def from_scales(t: str, depth: int = 0) -> bool:
        n = prod.get(t)
        return t == "scales" or (n is not None and depth < 4 and any(from_scales(i, depth + 1) for i in n.input))

    raw = next(t for t in mul.input if not from_scales(t))

    def subgraph_refs(n: onnx.NodeProto) -> list[str]:
        refs: list[str] = []
        for a in n.attribute:
            for sg in ([a.g] if a.type == onnx.AttributeProto.GRAPH else list(a.graphs)):
                for sn in sg.node:
                    refs += list(sn.input) + subgraph_refs(sn)
        return refs

    seen: set[str] = set()
    keep: set[int] = set()
    stack = [raw]
    while stack:
        t = stack.pop()
        if t in seen:
            continue
        seen.add(t)
        n = prod.get(t)
        if n is not None and id(n) not in keep:
            keep.add(id(n))
            stack += list(n.input) + subgraph_refs(n)
    sub = helper.make_graph(
        [n for n in g.node if id(n) in keep], "durations", [i for i in g.input if i.name in seen],
        [helper.make_tensor_value_info(raw, TensorProto.FLOAT, None)], [i for i in g.initializer if i.name in seen])
    return helper.make_model(sub, opset_imports=model.opset_import, ir_version=model.ir_version)


def solve_length_scale(raw: np.ndarray, target_frames: float) -> tuple[float, int]:
    """length_scale whose frame count sum(ceil(raw * ls)) is closest to target_frames (bisection)."""
    raw = raw[raw > 0].astype(np.float64)
    if raw.size == 0:
        return 1.0, 0

    def frames(ls: float) -> int:
        return int(np.ceil(raw * ls).sum())

    lo, hi = 0.01, 20.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if frames(mid) < target_frames:
            lo = mid
        else:
            hi = mid
    best = min((lo, hi), key=lambda s: abs(frames(s) - target_frames))
    return best, frames(best)


@dataclass
class PiperModelInfo:
    path: Path
    sample_rate: int
    num_speakers: int
    speaker_id_map: dict[str, int]
    espeak_voice: str


class PiperEngine:
    """One loaded Piper voice model (possibly multi-speaker)."""

    engine_id = "piper"

    def __init__(self, model_path: Path, threads: int = 0):
        from piper_tts import PiperVoice
        from piper_tts.config import PiperConfig
        import json

        self.model_path = Path(model_path)
        cfg_path = Path(str(model_path) + ".json")
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg_dict = json.load(f)
        self.config = PiperConfig.from_dict(cfg_dict)

        model = onnx.load(str(model_path))
        self.seeded = patch_seeded_noise(model) > 0
        self.mix_speakers = patch_speaker_mix(model)
        opts = onnxruntime.SessionOptions()
        if threads > 0:
            opts.intra_op_num_threads = threads
        self.session = onnxruntime.InferenceSession(
            model.SerializeToString(), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        # Exact speed: a small model (text encoder + duration predictor, no audio decoder) gives each phoneme's
        # raw duration, so the length_scale that produces exactly the requested length can be solved for.
        # The session is created on first use (about 1 s), so voices used at normal speed do not pay for it.
        self._duration_bytes: bytes | None = None
        self._duration_session = None
        self._duration_opts = opts
        try:
            self._duration_bytes = duration_submodel(model).SerializeToString()
        except Exception as e:  # noqa: BLE001 - fall back to the measured calibration curve
            log.warning("%s: no duration model (%s); speed uses the calibration curve", self.model_path.name, e)
        from .phonemizers import ensure_g2pw, resources_dir

        if str(getattr(self.config.phoneme_type, "value", self.config.phoneme_type)) == "pinyin":
            ensure_g2pw()  # Chinese: g2pW model + bundled tokenizer/tables (downloads the model only if missing)

        # download_dir: where piper-tts looks for extra resources (the Chinese g2pW model)
        self._voice = PiperVoice(config=self.config, session=self.session, download_dir=resources_dir())
        # Telugu models: map English-only phonemes to Telugu ones (see phoneme_map.py)
        self.adapt_english = self.config.espeak_voice == "te"
        self._input_names = {i.name for i in self.session.get_inputs()}
        self._lock = threading.Lock()
        self.info = PiperModelInfo(
            path=self.model_path,
            sample_rate=self.config.sample_rate,
            num_speakers=self.config.num_speakers,
            speaker_id_map=dict(self.config.speaker_id_map or {}),
            espeak_voice=self.config.espeak_voice,
        )
        del model
        log.info("Loaded Piper model %s (seeded=%s, speakers=%d, mixable=%s)", self.model_path.name, self.seeded,
                 self.config.num_speakers, bool(self.mix_speakers))

    _CALIBRATION_TEXT = "1 2 3 4 5 6 7 8 9 10 11 12 13 14 15"
    _GRID = (0.3, 0.45, 0.6, 0.75, 0.9, 1.0, 1.15, 1.35, 1.6, 2.0, 2.5, 3.0, 3.6)

    def _duration_curve(self) -> tuple[np.ndarray, np.ndarray]:
        """Measured (length_scale, relative speech length) pairs for this model.

        Speech length is not proportional to length_scale for every model (en_US-libritts_r, for example,
        responds much more weakly), so the speed setting is mapped through this measured curve. It is
        measured once per model on a digit sequence, which espeak-ng reads in every language.
        """
        curve = getattr(self, "_curve", None)
        if curve is None:
            import json

            from ..config import get_settings

            cache = get_settings().data_dir / "calibration.json"
            key = f"{self.model_path.name}:{self.model_path.stat().st_size}:v1"
            try:
                saved = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
            except (OSError, ValueError):
                saved = {}
            # curves measured at build time for the shipped voices (scripts/build_calibration.py)
            shipped = Path(__file__).with_name("calibration.json")
            try:
                known = json.loads(shipped.read_text(encoding="utf-8")) if shipped.exists() else {}
            except (OSError, ValueError):
                known = {}
            if key in saved or key in known:
                curve = (np.array(self._GRID), np.array(saved.get(key) or known[key], dtype=np.float64))
            else:
                try:
                    lens = [len(self.synthesize(self._CALIBRATION_TEXT, length_scale=g, seed=1)) for g in self._GRID]
                    rel = np.array(lens, dtype=np.float64) / max(1, lens[self._GRID.index(1.0)])
                    rel = np.maximum.accumulate(rel)  # enforce monotonic
                    curve = (np.array(self._GRID), rel)
                    saved[key] = [round(float(x), 4) for x in rel]
                    try:
                        cache.write_text(json.dumps(saved), encoding="utf-8")
                    except OSError:
                        pass  # cache is optional
                except Exception:  # noqa: BLE001 - calibration must never break synthesis
                    curve = (np.array([0.25, 1.0, 4.0]), np.array([0.25, 1.0, 4.0]))
            self._curve = curve
            log.info("%s: duration curve %s", self.model_path.name, np.round(curve[1], 2).tolist())
        return curve

    def length_scale_for(self, factor: float) -> float:
        """length_scale that makes speech `factor` times as long as the model's normal pace."""
        grid, rel = self._duration_curve()
        base = float(self.config.length_scale or 1.0)
        if np.all(np.diff(rel) <= 0):
            return base * float(factor)
        # strictly increasing points only, then invert by interpolation (log domain), extrapolate linearly
        keep = np.concatenate([[True], np.diff(rel) > 1e-6])
        g, r = np.log(grid[keep]), np.log(rel[keep])
        x = np.log(max(1e-3, float(factor)))
        if x <= r[0]:
            y = g[0] + (x - r[0]) * (g[1] - g[0]) / (r[1] - r[0])
        elif x >= r[-1]:
            y = g[-1] + (x - r[-1]) * (g[-1] - g[-2]) / (r[-1] - r[-2])
        else:
            y = float(np.interp(x, r, g))
        return base * float(np.clip(np.exp(y), 0.2, 5.0))

    @property
    def defaults(self) -> dict:
        return {"noise_scale": self.config.noise_scale, "noise_w": self.config.noise_w_scale,
                "length_scale": self.config.length_scale}

    def speaker_weights(self, speaker_id: int | None = None, mix: dict[int, float] | None = None) -> np.ndarray:
        """[1, num_speakers] weights: one-hot for a single speaker, normalised for a blend."""
        n = self.mix_speakers
        w = np.zeros((1, n), dtype=np.float32)
        if mix:
            for sid, weight in mix.items():
                if not 0 <= sid < n:
                    raise ValueError(f"speaker index {sid} out of range 0..{n - 1}")
                w[0, sid] += max(0.0, float(weight))
            total = float(w.sum())
            if total <= 0:
                raise ValueError("speaker blend weights must not all be zero")
            return w / total
        sid = self.config.default_speaker_id if speaker_id is None else speaker_id
        w[0, int(sid or 0)] = 1.0
        return w

    @property
    def duration_session(self):
        """ONNX session of the duration model (see duration_submodel), or None if this graph has none."""
        if self._duration_session is None and self._duration_bytes is not None:
            try:
                self._duration_session = onnxruntime.InferenceSession(
                    self._duration_bytes, sess_options=self._duration_opts, providers=["CPUExecutionProvider"])
                self._duration_inputs = {i.name for i in self._duration_session.get_inputs()}
            except Exception as e:  # noqa: BLE001
                log.warning("%s: duration model failed to load (%s)", self.model_path.name, e)
                self._duration_bytes = None
        return self._duration_session

    def _speech_span(self, ids: list[int], raw: np.ndarray) -> np.ndarray:
        """Durations from the first to the last spoken phoneme (no silent edge tokens or end punctuation)."""
        silent = getattr(self, "_silent_ids", None)
        if silent is None:
            import unicodedata

            silent = {i for k, v in (self.config.phoneme_id_map or {}).items()
                      if k in ("_", "^", "$", " ") or all(unicodedata.category(c).startswith("P") for c in k)
                      for i in (v if isinstance(v, list) else [v])}
            self._silent_ids = silent
        if len(raw) != len(ids):
            return raw
        spoken = [j for j, x in enumerate(ids) if x not in silent]
        return raw[spoken[0]:spoken[-1] + 1] if spoken else raw

    @property
    def sample_rate(self) -> int:
        return self.config.sample_rate

    def phonemize(self, text: str) -> list[list[str]]:
        if str(getattr(self.config.phoneme_type, "value", self.config.phoneme_type)) == "text":
            text = text.lower()  # letter-based voices (Ukrainian) were trained on lowercase text only
        return self._voice.phonemize(text)

    def synthesize(
        self,
        text: str,
        speaker_id: int | None = None,
        length_scale: float = 1.0,
        noise_scale: float | None = None,
        noise_w: float | None = None,
        seed: int = 0,
        sentence_gap_s: float = 0.15,
        speaker_mix: dict[int, float] | None = None,
        duration_factor: float | None = None,
    ) -> np.ndarray:
        """Synthesize text (Piper may split it into sub-sentences). Float32 mono.

        duration_factor: make the speech exactly this many times as long as the model's normal pace (overrides
        length_scale). Solved per sentence from the predicted phoneme durations; when the target is shorter than
        the model can go (every phoneme already one frame), the small remainder is time-stretched.
        """
        noise_scale = self.config.noise_scale if noise_scale is None else noise_scale
        noise_w = self.config.noise_w_scale if noise_w is None else noise_w
        exact = duration_factor is not None and abs(duration_factor - 1.0) > 1e-3
        if duration_factor is not None and not (exact and self.duration_session is not None):
            length_scale = self.length_scale_for(duration_factor) if exact else float(self.config.length_scale or 1.0)
            exact = False
        base_ls = float(self.config.length_scale or 1.0)
        pieces: list[np.ndarray] = []
        gap = np.zeros(int(self.sample_rate * sentence_gap_s * (duration_factor if exact else 1.0)),
                       dtype=np.float32)
        mix_w = self.speaker_weights(speaker_id, speaker_mix) if self.mix_speakers else None
        for i, phonemes in enumerate(self.phonemize(text)):
            if not phonemes:
                continue
            if self.adapt_english:
                from .phoneme_map import adapt_for_telugu

                phonemes = adapt_for_telugu(phonemes)
            ids = self._voice.phonemes_to_ids(phonemes)
            args = {
                "input": np.expand_dims(np.array(ids, dtype=np.int64), 0),
                "input_lengths": np.array([len(ids)], dtype=np.int64),
                "scales": np.array([noise_scale, length_scale, noise_w], dtype=np.float32),
            }
            if MIX_INPUT in self._input_names:
                args[MIX_INPUT] = mix_w
            elif "sid" in self._input_names:
                sid = self.config.default_speaker_id if speaker_id is None else speaker_id
                args["sid"] = np.array([sid or 0], dtype=np.int64)
            if SEED_INPUT in self._input_names:
                args[SEED_INPUT] = np.array([(int(seed) + 1000003 * i) % _MOD], dtype=np.int64)
            target = chosen = 0
            if exact:
                dargs = {k: v for k, v in args.items() if k in self._duration_inputs}
                with self._lock:
                    raw = self.duration_session.run(None, dargs)[0].reshape(-1)
                # solve on the spoken span only: the silent start/end tokens and final punctuation are trimmed
                # later and do not scale like speech
                span = self._speech_span(ids, raw)
                target = float(np.ceil(span[span > 0] * base_ls).sum()) * duration_factor
                ls, chosen = solve_length_scale(span, target)
                args["scales"] = np.array([noise_scale, ls, noise_w], dtype=np.float32)
            with self._lock:
                audio = self.session.run(None, args)[0].squeeze().astype(np.float32)
            if exact and chosen > 0 and abs(chosen / target - 1.0) > 0.01:
                from ..audio.processing import time_stretch

                audio = time_stretch(audio, chosen / target)  # beyond the model's range: stretch the rest
            if pieces:
                pieces.append(gap)
            pieces.append(audio)
        if not pieces:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(pieces)
