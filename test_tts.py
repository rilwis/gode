import numpy as np
from docx import Document
from tts import apply_dict, read_docx

pairs = [("Nibbāna", "Níp-ba-na"), ("Dhamma", "Đăm-ma")]
assert apply_dict("Con đường đến Nibbāna và dhamma.", pairs) == "Con đường đến Níp-ba-na và Đăm-ma."
assert apply_dict("Dhammapada", pairs) == "Dhammapada"  # không thay giữa từ

d = Document(); d.add_paragraph("Tiêu đề"); d.add_paragraph(""); d.add_paragraph("Đoạn 1"); d.add_paragraph("Đoạn 2")
d.save("/tmp/_t.docx")
assert read_docx("/tmp/_t.docx") == ("Tiêu đề", ["Đoạn 1", "Đoạn 2"])
print("ok")

from tts import split_sentences
assert split_sentences("Đây là câu thứ nhất đủ dài để đứng riêng. Câu ngắn. Câu này nối vào câu ngắn ở trước; không cắt ở chấm phẩy! Hết") == [
    "Đây là câu thứ nhất đủ dài để đứng riêng.", "Câu ngắn. Câu này nối vào câu ngắn ở trước; không cắt ở chấm phẩy!", "Hết"]

assert split_sentences("Số 1.5 không cắt.") == ["Số 1.5 không cắt."]
print("ok2")

from tts import char_errors
assert char_errors("thiền Vipassanā theo truyền thống Mogok rồi", "thiền vipassana theo truyền thống mô gốc rồi")[0] <= 1
assert char_errors("Đại Niệm Xứ", "đại niệm sứ") == (0, 1)
assert char_errors("ngài Ledi Sa-ya-đo hay", "Ngài Ledi-Saya-Do, Ngài Ledi-Saya-Do hay")[0] > 3  # đọc lặp
assert char_errors("Bên cạnh đó, Ngài Mogok", "Ngài Lady Sayadaw, bên cạnh đó, Ngài Mô Gốc")[0] > 3  # thừa từ
print("ok3")

from tts import part_names, join_parts, silence, write_mp3, read_mp3, SR, PAUSE_PARA
assert part_names(12) == ["phan-01_doan-01-05", "phan-02_doan-06-10", "phan-03_doan-11-12"]
assert part_names(5) == ["phan-01_doan-01-05"]
a, b = np.ones(SR, np.float32) * 0.1, np.ones(SR // 2, np.float32) * 0.2
assert len(join_parts([a, b])) == len(a) + len(silence(PAUSE_PARA)) + len(b)  # nghỉ đúng 1 khoảng giữa 2 phần

import tempfile
from pathlib import Path
p = Path(tempfile.mkdtemp()) / "x.mp3"
write_mp3(p, np.sin(np.arange(SR * 2) / 10).astype(np.float32) * 0.3)
assert p.exists() and not list(p.parent.glob(".*")) and abs(len(read_mp3(p)) - SR * 2) < SR * 0.1  # mp3 đọc lại đúng độ dài
print("ok4")

from tts import pause_bonus, PAUSE_MARK
assert pause_bonus("Nói ngắn gọn, có ba loại: a, b và c.") == 3 * PAUSE_MARK
assert pause_bonus("Câu ngắn. Câu sau, có dấu phẩy.") == 2 * PAUSE_MARK  # dấu chấm cuối câu không tính
assert pause_bonus("Không có dấu phẩy.") == 0
print("ok5")

from tts import syllables, syllable_rate, target_seconds, SPEED
assert syllables("Nói một cách ngắn gọn") == 5
assert syllables("nghiêng người khuyên quý vị") == 5
assert syllables("Vipassana Mogok") == 6 and syllables("đu kha vê đa na") == 5
r = syllable_rate("Một hai ba bốn, năm sáu bảy tám.", 2.3)  # 8 âm tiết, 1 dấu phẩy
assert abs(r - (2.3 - PAUSE_MARK) / 8) < 1e-9
assert abs(target_seconds("đu kha vê đa na", r) - 5 * r / SPEED) < 1e-9  # 5 âm tiết đủ 5 phần thời gian
print("ok6")
