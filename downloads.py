"""downloads - everything the programs download for the AI, fixed to one exact version and checked before it is used.

The same file is in FamilyCut, ProfMute and SubSync. (The Python packages are not here: uv checks those against the
checksums in uv.lock.)

  - Every file below is named by its exact version (a commit, a release) and its SHA-256 checksum. A file that does
    not match is deleted and never opened, so a file changed on the server, or on the way here, cannot get in.
  - Downloads are https only, also after a redirect.
  - Only the files listed below are taken out of llama.cpp's zip files, each one checked as well.
  - A file that is on the PC already (from an earlier version) is checked once and then remembered by its size and
    date, in checked-files.json: reading 7 GB again at every start would take too long.

A model you add to a list yourself (ProfMute's models.txt and voice-models.txt) is not in here, so it cannot be
checked; the programs say so when they use it.
"""
import hashlib
import json
import os
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKED = HERE / "checked-files.json"
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")     # a notice for developers, not for the messages

# ---------------------------------------------------------------- what is downloaded: checksum, size, name

# Hugging Face:  repository, commit, then its files
HUGGING_FACE = """
Systran/faster-whisper-large-v3 edaa852ec7e145841d8ffdb056a99866b5f0a478
  a9306624f5ec14270a014b647e5c316b6e03a662c369758d1b90697a7b0655b9 2394 config.json
  69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1 3087284237 model.bin
  7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711 340 preprocessor_config.json
  6d8cbd7cd0d8d5815e478dac67b85a26bbe77c1f5e0c6d76d1ce2abc0e5f21ca 2480617 tokenizer.json
  c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1 1068114 vocabulary.json
Systran/faster-whisper-large-v2 f0fe81560cb8b68660e564f55dd99207059c092e
  d86b7a7664a12559d644aa210a32ce9a7e03913e794b7ea4fb7182de69e273a7 2796 config.json
  bf2a9746382e1aa7ffff6b3a0d137ed9edbd9670c3b87e5d35f5e85e70d0333a 3086912962 model.bin
  fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab 2203239 tokenizer.json
  34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913 459861 vocabulary.txt
mobiuslabsgmbh/faster-whisper-large-v3-turbo 0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf
  b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e 2263 config.json
  e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da 1617884929 model.bin
  7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711 340 preprocessor_config.json
  297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd 2710337 tokenizer.json
  c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1 1068114 vocabulary.json
Systran/faster-distil-whisper-large-v3 c3058b475261292e64a0412df1d2681c06260fab
  90c55f775cc4e0bb17293d0bf12f96557a486f20dea886fabd8e6075a3588b21 2690 config.json
  b79368e19b6623813609431a6e5ee309a71506701ebc49fd7820e692dec7c5f5 1512927867 model.bin
  7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711 340 preprocessor_config.json
  6d8cbd7cd0d8d5815e478dac67b85a26bbe77c1f5e0c6d76d1ce2abc0e5f21ca 2480617 tokenizer.json
  c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1 1068114 vocabulary.json
Systran/faster-whisper-medium.en a29b04bd15381511a9af671baec01072039215e3
  4a1848ebabe7938d9797c15a2e8e4ce1d36e6fd4a43d096ae5955257c67c7962 2643 config.json
  11b220779aea4c6f3ce9d2549c8a95ea869ed84066864b999531ef53e594fe5b 1527904330 model.bin
  929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df 2128466 tokenizer.json
  ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf 422309 vocabulary.txt
Systran/faster-whisper-small.en d1d751a5f8271d482d14ca55d9e2deeebbae577f
  666a9605530ac1f61fa8177f3702b4dacec9966749e42610839fcc32661d5fae 2657 config.json
  62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a 483545366 model.bin
  929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df 2128466 tokenizer.json
  ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf 422309 vocabulary.txt
Systran/faster-whisper-base.en 3d3d5dee26484f91867d81cb899cfcf72b96be6c
  f3bc3821e9fc76a27bae538e11ae5b677dcdd352b4600429ce7951d398569aeb 2227 config.json
  2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef 145216508 model.bin
  929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df 2128466 tokenizer.json
  ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf 422309 vocabulary.txt
Systran/faster-whisper-tiny.en 0d3d19a32d3338f10357c0889762bd8d64bbdeba
  14b1b421a90349bc551b881461426b561a874049cb9e4c4864f2ca384f6a7cc5 2317 config.json
  1a5afae06a4db91c975c9a9d78be5cc110ee4ea022ad57d55492e4550e936b2a 75537502 model.bin
  929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df 2128466 tokenizer.json
  ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf 422309 vocabulary.txt
dots-studio/dots.tts.edit e2aea9cab95a802a63f1a491702a1cc8bf796b30
  1268ec3933b675b8ff4ddf688f2a6088795a122da8693645bf00a1232c4c8422 831 added_tokens.json
  44d5f08f3f72b837eaad09f13a54c1f9f4eb58d75240334548b7fd52a5437fa5 2427 chat_template.jinja
  9b09479d42321704efa7379d9fa51ccf9dbca7073e5683b8eacdc797da5a3c61 2196 config.json
  047cddab7ae613a43f7147ef0a7dead409f5a3875c2e40ab413fe2e4107d76e0 2893 latent_stats.pt
  5c109ba14558f0076296c783ac039a822db949ab91cd9ce01e80ff0fdf60f44b 2727 llm_config.json
  8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5 1671853 merges.txt
  12bb38bafcc59e8bc29eced971dff1a2426446ad57c1d2c3264d53d0d27b9b4b 4396292364 model.safetensors
  1cf3861c9dee79e4db34bd0b8a4155e68bed27a7c6274e168bb6ee4fed191c85 29150484 speaker_encoder.safetensors
  0dc3c8e414c45ce1556ef69cbd7aae42b51b9fe2eb30332b009fec330e626cfd 516 special_tokens_map.json
  c16521f66774c7a4774e5303b7c8ec5c99830c0be5aef6c6edde3ca2a5e05dd0 11423263 tokenizer.json
  5fec72f1ad92d8493770ebe6fbd8bf62645f0587bfa2b6e3e12d58c766b92096 5886 tokenizer_config.json
  ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910 2776833 vocab.json
  c0e45c08f480df67ac4c354b465355fcc7e2f6c8765263b6dfeddd1f4671c93d 723585584 vocoder.safetensors
google/gemma-4-12B-it-qat-q4_0-gguf 29d097773436b69ff9feafd636ab4cf873786537
  93567e57a8fe10b23569b9d9ec38cd005deedf71e29477c421a4b83f418a538b 6975879296 gemma-4-12b-it-qat-q4_0.gguf
  cb018338a7538a9814d994bfe54644c71eb7ed54e31eae2f721e45fd3c260da7 175115616 mmproj-gemma-4-12b-it-qat-q4_0.gguf
"""

GEMMA = "google/gemma-4-12B-it-qat-q4_0-gguf"
GEMMA_FILE = "gemma-4-12b-it-qat-q4_0.gguf"                 # 7 GB
MMPROJ_FILE = "mmproj-gemma-4-12b-it-qat-q4_0.gguf"         # 175 MB: lets Gemma see pictures
DOTS = "dots-studio/dots.tts.edit"
# also right, when it is on the PC already: dots.tts 1.1's main file (the only one that differs from the 1.0 above)
ALSO_RIGHT = {(DOTS, "model.safetensors"): (4396292364, "d5f08d64459bbd2f6bde1000fde7aa620736a2b762114c819d1e725820768966")}

WHISPER = {"large-v3": "Systran/faster-whisper-large-v3", "large": "Systran/faster-whisper-large-v3",
           "large-v2": "Systran/faster-whisper-large-v2",
           "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
           "turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
           "distil-large-v3": "Systran/faster-distil-whisper-large-v3",
           "medium.en": "Systran/faster-whisper-medium.en", "small.en": "Systran/faster-whisper-small.en",
           "base.en": "Systran/faster-whisper-base.en", "tiny.en": "Systran/faster-whisper-tiny.en"}

# single files, by address (both addresses of the first one: lists written before this version have the second)
_KIM = (913106900, "87201f4d31afb5bc79993230fc49446918425574db48c01c405e44f365c7559e")
_CONFIGS = ("https://raw.githubusercontent.com/ZFTurbo/Music-Source-Separation-Training/"
            "5a3e16d1f7e6ac489bddbeb25069595527e170ce/configs/")
WAV2VEC2 = "https://download.pytorch.org/torchaudio/models/wav2vec2_fairseq_large_lv60k_asr_ls960.pth"
FILES = {
    "https://huggingface.co/KimberleyJSN/melbandroformer/resolve/ac9b0614ab3cd7f77219e18ba494dfd93956c348/"
    "MelBandRoformer.ckpt": _KIM,
    "https://huggingface.co/KimberleyJSN/melbandroformer/resolve/main/MelBandRoformer.ckpt": _KIM,
    _CONFIGS + "KimberleyJensen/config_vocals_mel_band_roformer_kj.yaml":
        (1721, "f63f38eb1e6e40a7db0dade714a5ae257555dd8748f4e774eae8679275a81926"),
    "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/"
    "model_bs_roformer_ep_317_sdr_12.9755.ckpt":
        (639331213, "5b84f37e8d444c8cb30c79d77f613a41c05868ff9c9ac6c7049c00aefae115aa"),
    _CONFIGS + "viperx/model_bs_roformer_ep_317_sdr_12.9755.yaml":
        (1881, "42e5635ceab7287b83d9591c9880966f0b61cff26a0a40a29d236bacb32e5f2c"),
    WAV2VEC2: (1262046195, "7a88965716fbd598a595209bf45c1210a18a6935cfb0cf53527fc986c5543ac7"),
}

# llama.cpp, which runs Gemma (the Windows build for NVIDIA cards): its two zip files, and every file in them
LLAMA_BUILD = "b11312"
_LLAMA = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_BUILD}/"
LLAMA_ZIPS = {
    _LLAMA + f"llama-{LLAMA_BUILD}-bin-win-cuda-12.4-x64.zip":
        (263389010, "c7e67ed12791e31e21aba6a15856bade791586e4a1cefa313ea207f441089133"),
    _LLAMA + "cudart-llama-bin-win-cuda-12.4-x64.zip":
        (391443627, "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6"),
}
LLAMA_FILES = """
  e40202fe4223c1cd2d2dce7beec59e1ed61c7801bd827309183be9b50e358f4c 100033536 cublas64_12.dll
  2a896460bef60ed57ef32b0875812f355a6984e671d638bb632f5e8c1d7a831f 473551360 cublasLt64_12.dll
  d28e42265da7462162a54da6b7a99ea4fa2caf8139d862bb500db875d0b32dfc 553984 cudart64_12.dll
  2c3bb2d4846872b1229945712516e5cc6b753e6ff38b13aaf6a6388ca53ae091 801280 ggml-base.dll
  71d6557a246ac45ea4756855b2a55ddacc9992fb282b751a21497b01e266f89c 1431552 ggml-cpu-alderlake.dll
  69d2f4c9cd791b0f5697725598a92a4151e4b805184b8f8efb6348c6120b895b 1657856 ggml-cpu-cannonlake.dll
  f6b0191e7b4b425489aef73b4bf5099276cc0cb777089fc24e5d4493f162a117 1642496 ggml-cpu-cascadelake.dll
  bc450855b212577e002b2c5c8fb0f504b015c1f1c90a242a69e2dd310c574904 1643520 ggml-cpu-cooperlake.dll
  91e4c62e174c228f35ac961b258099e81cbbaa4ed251067728c3a241c62cea38 1436160 ggml-cpu-haswell.dll
  4bd51f054adfa38c1f20451a1749cdeae2155008b4d68798163af3cae7e74cde 1649152 ggml-cpu-icelake.dll
  fc54967836f04a9c435c6b3a98c3d5e9089ec79cfc679f301b0c6ed2b26c2bd9 1307136 ggml-cpu-ivybridge.dll
  7689dc69d8bb4d9acf5c994feb50a6fab081f17eb276b9acdc634a8c0c491f7d 1310208 ggml-cpu-piledriver.dll
  f37015b0eac0c8f7d7d485361a99a75404b05e542e79704ae0598763e8b6c3db 1286656 ggml-cpu-sandybridge.dll
  78a24b4a0037f5d827f7988a2464d4c379c97b9b6bf35edc6a79f99ef2a479aa 1920000 ggml-cpu-sapphirerapids.dll
  953ad1fa4e312dbda930558ba362a19d219ef598420d90923442ca5a6f3da84f 1651712 ggml-cpu-skylakex.dll
  1aa6572a38e1eb2a5eebd65cdc35eee06ab3bea348ebbf6bc5cddfb6e3e4e8d1 916480 ggml-cpu-sse42.dll
  700778e3d8d01b972117b4be2986cc31b9bd4a84b06f587c4c34fb40c141bb93 908800 ggml-cpu-x64.dll
  054dda33c2b141f52678b070c73338b26eb3732ca30bdb339c256fba881b68e5 1649664 ggml-cpu-zen4.dll
  f73bfa0bc6756ad56f1f05443c556003e4bc4f75c0f150b188c968f829d1e2ac 568176128 ggml-cuda.dll
  e9e14695b052c1aaf2af676bd32af763bca49c72404f0399359b2c6f7c0d36d7 117248 ggml-rpc-server.exe
  18a109d0080bcadf120bcd82163b98c90bcea9d1a6f0cc00a6065cd7e37ab990 168448 ggml-rpc.dll
  6e8fed653ba22ff0c6d07d4d24d7a123040830291e39f28295d75d1d92662aee 79872 ggml.dll
  a12116ba72d1d6820407cf30be23da04ce79d6bb8a71a5ee71759c5a1faa6f1c 768000 libomp.dll
  fdad1758a9e1f9d5a81e18879b3406772115edc92c24bfa36b70c654f325e8e4 19741 LICENSE-LLVM-OpenMP
  11a42a52fec08ed5e583a95ac176850674c406d6f01c7d2e9aeea15011c3aa52 61952 llama-batched-bench-impl.dll
  258e778d40911193b51a414244cb37813281e32f6a45729b642d6aed1fbdac21 9216 llama-batched-bench.exe
  fbc221e11e285b91ba7984adc43d3a810dfbecc4814c54f471dd79a7f8b7ca5e 403968 llama-bench-impl.dll
  f73c7050ba1edcaa78fc20936afb340ea1c2fa59cfe14477248eb8d799b183f3 9216 llama-bench.exe
  b0ee205c64f319c9643b9d72774417e6f066ef9184f2aa82eb4c6f1b4a62f3b9 3302912 llama-cli-impl.dll
  8c63c93dd08b193408b6b4f7897f923a81efb674064ebc1fb35e032981ab7cfb 9216 llama-cli.exe
  c10b7ad6a14d446601710eb0634af44d385a16ad35d75ac68e6e078b0e6b00d6 7858176 llama-common.dll
  ca2732b2ac685bd9ca16ced9363c89928dc5e89cfeb4abe8a4fc3ed8d60661e8 136192 llama-completion-impl.dll
  d8798ec192bde4efcd54e4dfd68ac2fd220ec6686c60023f17a854ee13de5d8d 9216 llama-completion.exe
  05a1347494f4233e669b2867f27ba9c03f406e124334755d7a7d119b7a2f255a 43008 llama-fit-params-impl.dll
  a0c20c6315a9ccdcc972835ac134baae1cf1e0d6611bd404626e0b2b51237987 9216 llama-fit-params.exe
  70b0922003273411cd0d4a2e09a8bc2ba0de9f5cd09ad59f41f3e3ffe53d945b 27136 llama-gemma3-cli.exe
  c0f0e5e314bf251026ce0784687ed09eaaf62c00bcd574d3dce2fe8d37d56c98 60416 llama-gguf-split.exe
  3234a67c41b5107c8e939dcf3bfd0a97165b3e987a41d2525bc624b33ee22c8e 256000 llama-imatrix.exe
  70b0922003273411cd0d4a2e09a8bc2ba0de9f5cd09ad59f41f3e3ffe53d945b 27136 llama-llava-cli.exe
  70b0922003273411cd0d4a2e09a8bc2ba0de9f5cd09ad59f41f3e3ffe53d945b 27136 llama-minicpmv-cli.exe
  9138f86250ac7cde8806e17f045704f8aa759ddccc5fb806266000bbd6b8b048 92160 llama-mtmd-cli.exe
  1d4e41bc0a34a03bd4fb8c3dce57cc51f78bbdfeded7784f3c04931ec34cef33 55808 llama-mtmd-debug.exe
  006643a90b72bd355cf905b787bed06516eda9c7cddf020fa3facf07692c3908 197632 llama-perplexity-impl.dll
  6317cc0922e612dbda3705aaa20ccbff3ca2058f18270d2fd25e410b1737e9c8 9216 llama-perplexity.exe
  89d63958c1bf20915272152ea0100efa877e09e23e762c0909a221042cb88b2e 137216 llama-quantize-impl.dll
  454b53b478f54fafde9b4647c018024f5e49b04c0013331fe5a5e0d4f815dd15 9216 llama-quantize.exe
  70b0922003273411cd0d4a2e09a8bc2ba0de9f5cd09ad59f41f3e3ffe53d945b 27136 llama-qwen2vl-cli.exe
  d6ab336075acf50c9d6c069f85a1fe9f5da9755f356a491d3c5e6769add672d7 46592 llama-results.exe
  fbc1b59bfbabff8728ebecd137c3b6f69febf0953fa376cd5e4907fc0684dee4 8946688 llama-server-impl.dll
  e620563073ca405b36baa504ea01fc707af074b103cb95a23e550ec49177b183 9216 llama-server.exe
  b667cb118ec8ca9b30065fb65a7f07b3923600582a31b7075972ff5d50586e1f 58880 llama-tokenize.exe
  aa84ab4dbe6266af844cb8c67e16c104a420451463ce1fbe745aea655d3c5c49 41984 llama-tts.exe
  e61417c5a7275bba85f328dd169c57026941c694f9d65f5d9b982cb4798e6215 3270656 llama.dll
  407e2053d4738368c92dd24042de6b483bfc55c8c1b1ec021bb4e7e1e76fe512 104448 llama.exe
  d9b689cbe0140aba00cce7cf2be06a6a2583e0db14c56d199080381b2ce6b2a8 1794560 mtmd.dll
"""


def _rows(text):
    """"checksum size name" lines -> {name: (size, checksum)}"""
    return {name: (int(size), sha) for sha, size, name in (line.split(None, 2) for line in text.strip().splitlines())}


def _repos():
    out, lines = {}, []
    for line in HUGGING_FACE.strip().splitlines():
        if line.startswith(" "):
            lines.append(line)
            out[repo] = (commit, _rows("\n".join(lines)))
        else:
            (repo, commit), lines = line.split(), []
    return out


REPOS = _repos()                    # {repository: (commit, {file: (size, checksum)})}


class NotTheSame(RuntimeError):
    """A downloaded file is not the one it should be."""


# ---------------------------------------------------------------- checking

def checksum(path, stop=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 22):
            if stop:
                stop()
            h.update(block)
    return h.hexdigest()


def _remembered():
    try:
        d = json.loads(CHECKED.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _remember(path, sha):
    """(Only a time saver: when it cannot be written, the file is checked again next time.)"""
    st = os.stat(path)
    d = {p: v for p, v in _remembered().items() if os.path.exists(p)}
    d[os.path.abspath(path)] = [st.st_size, st.st_mtime_ns, sha]
    tmp = CHECKED.with_name(f"{CHECKED.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, CHECKED)
    except OSError:
        tmp.unlink(missing_ok=True)


def right(path, *pins, stop=None):
    """Is this file here, and exactly one of these (size, checksum)?"""
    try:
        st = os.stat(path)
    except OSError:
        return False
    shas = [sha for size, sha in pins if size == st.st_size]
    if not shas:
        return False
    known = _remembered().get(os.path.abspath(path))
    if known and known[:2] == [st.st_size, st.st_mtime_ns] and known[2] in shas:
        return True
    sha = checksum(path, stop)
    if sha in shas:
        _remember(path, sha)
        return True
    return False


# ---------------------------------------------------------------- downloading

class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _https(url):
    if urllib.parse.urlsplit(url).scheme.lower() != "https":
        raise NotTheSame(f"Not downloaded, because the address is not a secure one (https): {url}")


def get(url, target, pin, tell=None, stop=None):
    """Download url to target, and put it there only when it is exactly the file pin = (size, checksum) says. A broken
    download goes on where it stopped. tell(bytes done, bytes in all) is called as it goes; stop() may raise to end
    it. pin None: a file that cannot be checked (a model the user added)."""
    _https(url)
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have and (pin is None or have > pin[0]):
        part.unlink()                               # nothing to check the two halves against, or too long: start again
        have = 0
    if not pin or have < pin[0]:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; model download)",
                                                   **({"Range": f"bytes={have}-"} if have else {})})
        with urllib.request.build_opener(_HttpsOnly()).open(req, timeout=60) as r:
            if have and r.status != 206:            # the server would not go on from there: start again
                have = 0
            total = pin[0] if pin else int(r.headers.get("Content-Length") or 0)
            last = 0.0
            with open(part, "ab" if have else "wb") as f:
                while block := r.read(1 << 20):
                    if stop:
                        stop()
                    f.write(block)
                    have += len(block)
                    if pin and have > pin[0]:
                        break                       # longer than it can be: not our file
                    if tell and (time.time() - last > 1 or have == total):
                        tell(have, total)
                        last = time.time()
        if total and have < total:
            raise RuntimeError(f"The download of {target.name} broke off. Try again: it goes on from there.")
    if pin:
        if part.stat().st_size != pin[0] or checksum(part, stop) != pin[1]:
            part.unlink()
            raise NotTheSame(f"{target.name} was downloaded but is not the file it should be (its checksum is "
                             f"different), so it was deleted and not used. Try again; if this keeps happening, look for "
                             f"a newer version of the program.")
    os.replace(part, target)
    if pin:
        _remember(target, pin[1])
    return target


def hugging_face(repo, name, target, tell=None, stop=None):
    """One of the files above from Hugging Face, at target: downloaded when it is not there or not right."""
    commit, files = REPOS[repo]
    also = [ALSO_RIGHT[repo, name]] if (repo, name) in ALSO_RIGHT else []
    if not right(target, files[name], *also, stop=stop):
        get(f"https://huggingface.co/{repo}/resolve/{commit}/{name}", target, files[name], tell, stop)
    return Path(target)


def hugging_face_folder(repo, folder, tell=None, stop=None):
    """All files of a repository above, in a folder."""
    for name in REPOS[repo][1]:
        hugging_face(repo, name, Path(folder) / name, tell, stop)
    return Path(folder)


def have_folder(repo, folder):
    """Are all its files there? (by name only: no checking)"""
    return all((Path(folder) / name).is_file() for name in REPOS[repo][1])


def llama(folder, tell=None, stop=None):
    """llama.cpp in this folder, every file checked. -> llama-server.exe"""
    folder = Path(folder)
    files = _rows(LLAMA_FILES)
    if not all(right(folder / name, pin, stop=stop) for name, pin in files.items()):
        for url, pin in LLAMA_ZIPS.items():
            z = folder / url.rsplit("/", 1)[1]
            get(url, z, pin, tell, stop)
            unzip(z, folder, files)
            z.unlink()
        wrong = [name for name, pin in files.items() if not right(folder / name, pin, stop=stop)]
        if wrong:
            raise NotTheSame(f"llama.cpp could not be put in place: {wrong[0]} is not the file it should be.")
    return folder / "llama-server.exe"


def unzip(z, folder, files):
    """Take the files listed ({name: (size, checksum)}) out of a zip file, and nothing else. The names come from the
    list, never from the zip file, so nothing can be written outside the folder."""
    with zipfile.ZipFile(z) as f:
        inside = {i.filename: i for i in f.infolist()}
        for name, (size, sha) in files.items():
            if name not in inside:
                continue
            if inside[name].file_size != size:
                raise NotTheSame(f"{name} in {Path(z).name} is not the file it should be.")
            part, h = folder / (name + ".part"), hashlib.sha256()
            with f.open(inside[name]) as src, open(part, "wb") as out:
                while block := src.read(1 << 20):
                    h.update(block)
                    out.write(block)
            if h.hexdigest() != sha:
                part.unlink()
                raise NotTheSame(f"{name} in {Path(z).name} is not the file it should be.")
            os.replace(part, folder / name)
            _remember(folder / name, sha)


# ---------------------------------------------------------------- Whisper

def whisper_repo(name):
    """The repository above a Whisper model's name stands for, or None: a model the user added."""
    repo = WHISPER.get(name, name)
    return repo if repo in REPOS else None


def whisper_here(name):
    """Is this Whisper model on this PC? (nothing is downloaded, nothing checked)"""
    from faster_whisper import utils
    repo = whisper_repo(name)
    try:
        folder = utils.download_model(name, local_files_only=True, revision=REPOS[repo][0] if repo else None)
        return have_folder(repo, folder) if repo else True
    except Exception:
        return False


def whisper(name, say=print):
    """A Whisper model by its name, downloaded when needed and checked. -> its folder, for WhisperModel(). It stays
    where faster-whisper keeps its models (Hugging Face's folder in the user's profile), so programs share it. A
    folder, or a model the user added, is handed back as it is."""
    repo = whisper_repo(name)
    if repo is None:
        if not os.path.isdir(name):
            say(f"    Note: {name} is not one of this program's own models, so its files cannot be checked.")
        return name
    from faster_whisper.utils import disabled_tqdm
    from huggingface_hub import snapshot_download
    commit, files = REPOS[repo]

    def wrong(folder):
        return [n for n, pin in files.items() if not right(os.path.join(folder, n), pin)]
    try:
        folder = snapshot_download(repo, revision=commit, allow_patterns=list(files), local_files_only=True)
    except Exception:                               # not on this PC yet
        folder = None
    if folder and not wrong(folder):
        return folder
    damaged = bool(folder) and have_folder(repo, folder)
    folder = snapshot_download(repo, revision=commit, allow_patterns=list(files), force_download=damaged,
                               tqdm_class=disabled_tqdm)
    bad = wrong(folder)
    if bad:
        raise NotTheSame(f"The Whisper model {name} was downloaded but {bad[0]} is not the file it should be (its "
                         f"checksum is different), so it is not used. Try again; if this keeps happening, look for a "
                         f"newer version of the program.")
    return folder
