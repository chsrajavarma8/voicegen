"""Registry of downloadable model files, pinned to exact revisions with checksums."""

from __future__ import annotations

from dataclasses import dataclass, field

PIPER_REV = "97f2183611472245675bc257b5849a85ad0e853e"
PIPER_BASE = f"https://huggingface.co/rhasspy/piper-voices/resolve/{PIPER_REV}"
SHERPA_SPK = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models"


@dataclass(frozen=True)
class ModelFile:
    rel_path: str          # path under models/
    url: str
    size: int
    checksum: str          # hex digest
    algo: str = "sha256"   # "sha256" or "gitsha1" (git blob id, used for small non-LFS files)


@dataclass(frozen=True)
class ModelPackage:
    id: str
    name: str
    engine: str
    group: str             # "core" (installed by default) or "optional"
    languages: tuple[str, ...]
    files: tuple[ModelFile, ...]
    code_license: str
    weights_license: str
    data_license: str
    commercial: bool | None  # None = not verified
    notes: str = ""
    requires_login: bool = False
    hf_repo: str | None = None   # for Hugging Face snapshot models (engines with many files)
    extra_pip: tuple[str, ...] = field(default_factory=tuple)
    # Shipped inside the Windows installer. Only models whose licenses clearly allow redistribution.
    bundle: bool = False

    @property
    def total_size(self) -> int:
        return sum(f.size for f in self.files)


def _piper(lang_dir: str, name: str, onnx_size: int, onnx_sha: str, json_size: int, json_sum: str,
           json_algo: str = "sha256", onnx_algo: str = "sha256") -> tuple[ModelFile, ModelFile]:
    stem = f"{lang_dir.split('/')[-1]}-{name}-medium"
    base = f"{PIPER_BASE}/{lang_dir}/{name}/medium/{stem}"
    return (
        ModelFile(f"piper/{stem}.onnx", f"{base}.onnx", onnx_size, onnx_sha, onnx_algo),
        ModelFile(f"piper/{stem}.onnx.json", f"{base}.onnx.json", json_size, json_sum, json_algo),
    )


GPL = "GPL-3.0-or-later (piper-tts, espeak-ng)"

PACKAGES: dict[str, ModelPackage] = {
    p.id: p
    for p in [
        ModelPackage(
            "te_IN-venkatesh-medium", "Piper Telugu – venkatesh", "piper", "core", ("te", "en"),
            _piper("te/te_IN", "venkatesh", 63516050,
                   "dfaa5b7833cd48d946f3fe18c9c934aaa4e8590aac6922fddf34783a694c3c87", 4973,
                   "59bad556763d1f24b3434201d7bdee275bb1a70db3e1c65d38e6c3d39b224343"),
            GPL, "MIT", "CC-BY-4.0 (AI4Bharat IndicVoices-R)", True, bundle=True,
        ),
        ModelPackage(
            "te_IN-padmavathi-medium", "Piper Telugu – padmavathi", "piper", "core", ("te", "en"),
            _piper("te/te_IN", "padmavathi", 63516050,
                   "414aa5960d91ceb6e45bbdf8c27fdc71af09f205130d7be4e99470f3c2cfa57d", 4974,
                   "6c86e4ee99d379815f78a75f23cdad62ccf50370062dd915c233d6e22de7109f"),
            GPL, "MIT", "CC-BY-4.0 (AI4Bharat IndicVoices-R)", True, bundle=True,
        ),
        ModelPackage(
            "te_IN-maya-medium", "Piper Telugu – maya", "piper", "core", ("te", "en"),
            _piper("te/te_IN", "maya", 63221984,
                   "002f00fa441e8c2d8b60d3489d33773696aff084afa6d2ceec450c6e3ab0b719", 6161,
                   "645ac8f3810429be4d179f7d1d1927411ef0c1cfd05cbdd959e14fac3256bd92"),
            GPL, "MIT", "IIT Madras Indic TTS EULA (custom)", None,
            notes="Training-data license is a custom IIT Madras agreement; commercial and redistribution terms "
                  "not verified, so it is not bundled with the installer. Download it in the app if you accept "
                  "the IIT Madras terms.",
        ),
        ModelPackage(
            "te_IN-google-medium", "Piper Telugu – google (39 speakers)", "piper", "core", ("te", "en"),
            _piper("te/te_IN", "google", 76829619,
                   "fee5f3cb88cb8658172b27e06e931da20fe4edb6b82138dbb9f3c3ccba7316d0", 6981,
                   "f318848e8a58054258e7e7e106662c57a59311d23650ce884bd80924a6d86ff8"),
            GPL, "MIT", "CC-BY-SA-4.0 (OpenSLR 66)", True, bundle=True,
        ),
        ModelPackage(
            "en_US-libritts_r-medium", "Piper English (US) – LibriTTS-R (904 speakers)", "piper", "core", ("en",),
            _piper("en/en_US", "libritts_r", 78580914, "bb2c2776cffbfd736c7c497f620c0ca6", 20123,
                   "c740db18a0dab11b13ce0292ea1196c6", "md5", "md5"),
            GPL, "MIT", "CC-BY-4.0 (LibriTTS-R, OpenSLR 141)", True, bundle=True,
        ),
        ModelPackage(
            "en_GB-cori-medium", "Piper English (UK) – cori", "piper", "core", ("en",),
            _piper("en/en_GB", "cori", 63221984, "82937b3877db782440eecfe0b8cb204c", 6354,
                   "01fe92fbeb956e4dec8c996e213cb085", "md5", "md5"),
            GPL, "MIT", "CC-BY-4.0 (Hi-Fi TTS, NVIDIA; LibriVox reader Cori Samuel)", True, bundle=True,
        ),
        ModelPackage(
            "speaker-wespeaker-resnet34", "WeSpeaker ResNet34 speaker embeddings", "speaker", "core", (),
            (ModelFile("speaker/wespeaker_en_voxceleb_resnet34_LM.onnx",
                       f"{SHERPA_SPK}/wespeaker_en_voxceleb_resnet34_LM.onnx", 26530589,
                       "ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b"),),
            "Apache-2.0 (sherpa-onnx, WeSpeaker)", "Apache-2.0 (WeSpeaker)", "VoxCeleb (CC-BY-4.0)", True,
            notes="Used only to measure voice similarity, never to generate speech.",
        ),
        ModelPackage(
            "hi_IN-pratham-medium", "Piper Hindi – pratham", "piper", "optional", ("hi",),
            _piper("hi/hi_IN", "pratham", 63516050,
                   "169964b0871667f6793416d4b35e97357a68ba1ad01df8580c28048989ee7693", 4970,
                   "1633bac3c701633fb4111678e5eaa0d3ad176bc7", "gitsha1"),
            GPL, "MIT", "CC BY-NC-SA 4.0 (model card)", False,
        ),
        ModelPackage(
            "hi_IN-priyamvada-medium", "Piper Hindi – priyamvada", "piper", "optional", ("hi",),
            _piper("hi/hi_IN", "priyamvada", 63516050,
                   "aa63bcf2cd493b55a450f280e23cf77f03afc9af7015e6e5acd43b652f166c88", 4973,
                   "4e876ec43173468ba94ca639b832eb02d25a7360", "gitsha1"),
            GPL, "MIT", "CC BY-NC-SA 4.0 (model card)", False,
        ),
        ModelPackage(
            "hi_IN-rohan-medium", "Piper Hindi – rohan", "piper", "optional", ("hi",),
            _piper("hi/hi_IN", "rohan", 63221984,
                   "e82106e40596a508ee0fabea75cdcd0386cb2a7df87a26e81aef9b08d79eb592", 6357,
                   "884e2c213efd6206bd2b97b69b9394fdeee0dc9d", "gitsha1"),
            GPL, "MIT", "IIT Madras Indic TTS EULA (custom)", None,
        ),
        ModelPackage(
            "indic-parler-tts", "Indic Parler-TTS (AI4Bharat)", "parler", "optional", ("te", "en", "hi"),
            (), "Apache-2.0", "Apache-2.0", "see model card", True,
            notes="Gated: log in to Hugging Face and accept the terms first. 3.75 GB, slow on CPU.",
            requires_login=True, hf_repo="ai4bharat/indic-parler-tts",
            extra_pip=("torch", "transformers<4.47", "git+https://github.com/huggingface/parler-tts.git"),
        ),
        ModelPackage(
            "omnivoice", "OmniVoice (k2-fsa) – reference-conditioned voices", "omnivoice", "optional",
            ("te", "en", "hi"), (), "Apache-2.0", "CC-BY-NC – NON-COMMERCIAL", "Emilia and others", False,
            notes="Non-commercial weights. Used only for voices made from your own, consented recordings.",
            hf_repo="k2-fsa/OmniVoice", extra_pip=("torch", "torchaudio", "omnivoice"),
        ),
    ]
}

PIPER_HF_TREE = "https://huggingface.co/api/models/rhasspy/piper-voices"


def core_packages() -> list[ModelPackage]:
    return [p for p in PACKAGES.values() if p.group == "core"]
