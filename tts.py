"""Gode: input/*.docx → output/*.mp3, đọc bằng giọng clone từ giong-mau.wav (OmniVoice).

Mỗi chương được đọc thành từng phần, mỗi phần tối đa 5 đoạn (phần 1 có thêm tiêu đề):
  output/<chương>/phan-01_doan-01-05.mp3, phan-02_doan-06-10.mp3, ...
Khi đủ các phần thì ghép thành output/<chương>.mp3.
Đọc lại một phần: xoá file mp3 của phần đó rồi chạy lại; các phần còn lại được giữ nguyên
và file tổng được ghép lại.

Dùng: python tts.py [mẫu tên file] [số phần đầu để thử]
  python tts.py                    mọi chương
  python tts.py "01_*.docx" 1      chỉ đọc phần 1 của chương 01 (chưa ghép file tổng)
"""
import re
import subprocess
import sys
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import soundfile as sf
from docx import Document

ROOT = Path(__file__).parent  # gode/: code, giọng mẫu, từ điển, input/, output/
INPUT, OUTPUT = ROOT / "input", ROOT / "output"
SR = 24000
PAUSE_TITLE, PAUSE_PARA, PAUSE_SENT = 1.0, 0.7, 0.25
PART_SIZE = 5  # số đoạn mỗi phần
NUM_STEP = 64  # model mặc định 32; cao hơn thì nhịp đọc mượt hơn nhưng chậm hơn
SPEED = 0.95  # < 1 đọc chậm lại (0.95 = chậm 5%)
TITLE_SPEED = 0.6  # tiêu đề chương đọc chậm, rõ hơn
PAUSE_MARK = 0.3  # giây cộng thêm cho mỗi dấu , ; : – — trong câu, để model có thời gian ngắt nghỉ


MAX_TRIES = 5  # đọc lại câu tối đa bấy nhiêu lần nếu Whisper nghe thấy thừa/thiếu chữ
MAX_EXTRA = 3  # số ký tự thừa/thiếu cho phép (Whisper hay viết tên Pali lệch vài ký tự)
MIN_SENT = 30  # câu ngắn hơn (ký tự) thì gộp với câu sau: câu quá ngắn dễ bị model thêm từ


def split_sentences(text):
    """Cắt sau . ! ? … để mỗi câu sinh riêng, tránh model tự cắt giữa câu."""
    out = []
    for s in re.split(r"(?<=[.!?…])\s+", text):
        if out and len(out[-1]) < MIN_SENT:
            out[-1] += " " + s
        elif s.strip():
            out.append(s)
    return out


def letters(t):
    """Chữ thường, bỏ dấu, bỏ khoảng trắng: Whisper hay sai dấu và tách "Mogok" thành "mô gốc"."""
    t = unicodedata.normalize("NFD", t.lower().replace("đ", "d"))
    return re.sub(r"[\W_]", "", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def char_errors(text, heard):
    """(ký tự thừa + thiếu, ký tự nghe khác). Thừa/thiếu nhiều = model đọc thêm/bỏ từ."""
    a, b = letters(text), letters(heard)
    extra = diff = 0
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            extra += abs((i2 - i1) - (j2 - j1))
            diff += min(i2 - i1, j2 - j1)
    return extra, diff


def read_docx(path):
    """Trả về (tiêu đề, [đoạn văn]) — bỏ dòng trống."""
    lines = [p.text.strip() for p in Document(path).paragraphs if p.text.strip()]
    return lines[0], lines[1:]


def load_dict():
    """tu-dien.txt: mỗi dòng `từ gốc = cách đọc`, dòng bắt đầu bằng # là ghi chú."""
    f = ROOT / "tu-dien.txt"
    pairs = []
    for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
        if "=" in line and not line.lstrip().startswith("#"):
            src, dst = (s.strip() for s in line.split("=", 1))
            if src:
                pairs.append((src, dst))
    pairs.sort(key=lambda p: -len(p[0]))  # từ dài thay trước để không bị từ ngắn ăn mất
    return pairs


def apply_dict(text, pairs):
    for src, dst in pairs:
        text = re.sub(rf"(?<!\w){re.escape(src)}(?!\w)", dst, text, flags=re.IGNORECASE)
    return text


def part_names(n_paras):
    """Tên file từng phần: phan-01_doan-01-05, phan-02_doan-06-10, ..."""
    return [f"phan-{k + 1:02d}_doan-{a + 1:02d}-{min(a + PART_SIZE, n_paras):02d}"
            for k, a in enumerate(range(0, n_paras, PART_SIZE))]


def silence(seconds):
    return np.zeros(int(SR * seconds), np.float32)


def write_mp3(path, audio):
    """Ghi ra file tạm rồi mới đổi tên, để file dở dang không bị coi là đã xong."""
    wav, tmp = path.with_name(f".{path.stem}.wav"), path.with_name(f".{path.stem}.tmp.mp3")
    sf.write(wav, audio, SR)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-b:a", "128k", tmp], check=True)
    tmp.rename(path)
    wav.unlink()


def read_mp3(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def join_parts(parts):
    """Ghép các phần, giữa hai phần là khoảng nghỉ giữa hai đoạn."""
    out = []
    for a in parts:
        out += [a, silence(PAUSE_PARA)]
    return np.concatenate(out[:-1])


_model = None


def load_model():
    """Chỉ nạp OmniVoice + Whisper khi thật sự có phần cần đọc (chỉ ghép thì không cần GPU)."""
    global _model
    if _model is None:
        import torch
        from omnivoice import OmniVoice
        if torch.cuda.is_available():  # Colab GPU
            device, dtype = "cuda:0", torch.float16
        else:
            device, dtype = ("mps" if torch.backends.mps.is_available() else "cpu"), torch.float32
        model = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map=device, dtype=dtype)
        # lời mẫu đi qua từ điển như văn bản, để model nghe và thấy cùng một cách viết
        ref_text = apply_dict((ROOT / "giong-mau.txt").read_text(encoding="utf-8").strip(), load_dict()) or None
        voice = model.create_voice_clone_prompt(ref_audio=str(ROOT / "giong-mau.wav"), ref_text=ref_text)
        model.load_asr_model()  # Whisper để kiểm tra audio có đọc đúng văn bản không
        ref_seconds = voice.ref_audio_tokens.size(-1) / model.audio_tokenizer.config.frame_rate
        _model = (model, voice, syllable_rate(voice.ref_text, ref_seconds))
    return _model


def pause_bonus(s):
    """Thời gian ngắt nghỉ trong câu: mỗi dấu , ; : – — và dấu chấm giữa câu (câu ngắn đã gộp)."""
    return PAUSE_MARK * len(re.findall(r"[,;:–—]|[.!?…](?=\s+\S)", s))


def syllables(t):
    """Đếm âm tiết = số cụm nguyên âm (bỏ dấu). Đúng cho tiếng Việt ("nghiêng" = 1) và cả từ Pali/Latin
    ("Vipassana" = 4), khác với đếm chữ cái: "đu kha" ít chữ nhưng vẫn là 2 âm tiết."""
    t = unicodedata.normalize("NFD", t.lower().replace("đ", "d"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    # shortcut: mỗi chữ số tính 1 âm tiết ("2026" đọc ra 8 tiếng), văn bản có nhiều số thì nên viết bằng chữ
    return len(re.findall(r"[aeiouy]+", t)) + len(re.findall(r"\d", t))


def syllable_rate(ref_text, ref_seconds):
    """Giây cho mỗi âm tiết, đo từ giọng mẫu (trừ phần ngắt nghỉ ở dấu câu)."""
    return (ref_seconds - pause_bonus(ref_text)) / max(1, syllables(ref_text))


def target_seconds(s, rate, speed=SPEED):
    """Thời lượng câu theo số âm tiết × nhịp đọc của giọng mẫu + nghỉ ở dấu câu, chia cho SPEED.
    OmniVoice tự ước lượng theo số chữ cái nên từ ngắn chữ (Pali phiên âm) bị thiếu giờ, dấu câu gần như 0."""
    return (syllables(s) * rate + pause_bonus(s)) / (speed or 1.0)


def say(s, speed=SPEED):
    """Đọc 1 câu; Whisper nghe lại, thừa/thiếu chữ thì đọc lại, giữ bản ít lỗi nhất."""
    model, voice, rate = load_model()
    best = None
    for _ in range(MAX_TRIES):  # model sinh ngẫu nhiên, đọc lại thường hết thừa từ
        audio = model.generate(text=s, language="vi", voice_clone_prompt=voice,
                               num_step=NUM_STEP, duration=target_seconds(s, rate, speed))[0]
        heard = model.transcribe((audio, SR))
        err = char_errors(s, heard)
        if best is None or err < best[0]:
            best = (err, audio, heard)
        if err[0] <= MAX_EXTRA:
            break
    return best


def read_part(units, has_title, pairs):
    """Đọc các đoạn của 1 phần → (audio, cảnh báo). Không có khoảng lặng ở đầu/cuối phần."""
    chunks, pos, warns = [], 0.0, []
    for i, para in enumerate(units):
        if has_title and i == 0 and not re.search(r"[.!?…]$", para):
            para += "."  # thiếu dấu kết câu thì model hay ngắt cụt chữ cuối, không hạ giọng
        if i:
            gap = PAUSE_TITLE if has_title and i == 1 else PAUSE_PARA
            chunks.append(silence(gap))
            pos += gap
        for j, s in enumerate(split_sentences(apply_dict(para, pairs))):
            if j:
                chunks.append(silence(PAUSE_SENT))
                pos += PAUSE_SENT
            (extra, _), audio, heard = say(s, TITLE_SPEED if has_title and i == 0 else SPEED)
            if extra > MAX_EXTRA:
                t = int(pos)
                warns.append(f"[{t // 60:02d}:{t % 60:02d}] thừa/thiếu {extra} ký tự\n"
                             f"  văn bản:    {s}\n  nghe được:  {heard}")
                print("     ⚠ " + warns[-1].replace("\n", "\n     "), flush=True)
            chunks.append(audio)
            pos += len(audio) / SR
    return np.concatenate(chunks), warns


def main():
    max_parts = int(sys.argv[2]) if len(sys.argv) > 2 else None
    pairs = load_dict()
    for path in sorted(INPUT.glob(sys.argv[1] if len(sys.argv) > 1 else "*.docx")):
        if path.name.startswith("~$"):  # file tạm của Word
            continue
        try:
            title, paras = read_docx(path)
            folder, final = OUTPUT / path.stem, OUTPUT / f"{path.stem}.mp3"
            files = [folder / f"{n}.mp3" for n in part_names(len(paras))]
            if not files:
                print(f"   ✗ {path.name}: không có đoạn nội dung nào sau tiêu đề", file=sys.stderr)
                continue
            todo = [k for k, f in enumerate(files) if not f.exists() and (max_parts is None or k < max_parts)]
            if not todo and final.exists() and final.stat().st_mtime >= max(f.stat().st_mtime for f in files):
                continue  # đã xong, không phần nào đọc lại
            print(f"→ {path.name}: {len(files)} phần, cần đọc {len(todo)}", flush=True)
            folder.mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            for k in todo:
                group = paras[k * PART_SIZE:(k + 1) * PART_SIZE]
                print(f"   {files[k].stem} ({time.time() - t0:.0f}s)", flush=True)
                audio, warns = read_part(([title] if k == 0 else []) + group, k == 0, pairs)
                write_mp3(files[k], audio)
                log = files[k].with_suffix(".can-nghe-lai.txt")
                log.unlink(missing_ok=True)  # bỏ cảnh báo cũ của lần đọc trước
                if warns:
                    log.write_text("\n\n".join(warns) + "\n", encoding="utf-8")
                print(f"   ✓ {files[k].name}: {len(audio) / SR:.0f}s audio, {len(warns)} câu cần nghe lại"
                      + (f" (xem {log.name})" if warns else ""), flush=True)
            if all(f.exists() for f in files):
                write_mp3(final, join_parts([read_mp3(f) for f in files]))
                print(f"   ✓ ghép xong {final.name} ({time.time() - t0:.0f}s)", flush=True)
            else:
                print(f"   (chưa ghép {final.name}: còn {sum(not f.exists() for f in files)} phần chưa đọc)")
        except Exception as e:
            print(f"   ✗ Lỗi {path.name}: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
