# Gode

Gode chuyển file Word (`.docx`) thành file mp3, đọc bằng giọng của bạn. Ứng dụng dùng model [OmniVoice](https://github.com/k2-fsa/OmniVoice) để bắt chước giọng từ một đoạn ghi âm mẫu ngắn. Gode đọc tốt tiếng Việt và có từ điển để sửa cách đọc từ ngoại ngữ, ví dụ Pali.

Model cần GPU, nên cách dễ nhất là chạy trên Google Colab. Máy tính thường chạy rất chậm.

## Cấu trúc thư mục

```
gode/
├── input/          bỏ các file .docx cần đọc vào đây
├── output/         các file mp3 được lưu ở đây
├── giong-mau.wav   giọng mẫu (bản ghi âm giọng của bạn)
├── giong-mau.txt   lời của giọng mẫu, gõ đúng từng chữ
├── tu-dien.txt     từ điển cách đọc
├── colab.ipynb     notebook để chạy trên Google Colab
└── tts.py          chương trình chính
```

## 1. Chuẩn bị file Word

- Mỗi chương là một file `.docx`. Đặt số thứ tự ở đầu tên file để giữ đúng thứ tự, ví dụ `01_Chuong_mot.docx`, `02_Chuong_hai.docx`.
- Dòng đầu tiên của file là tiêu đề. Tiêu đề được đọc chậm hơn, sau đó nghỉ 1 giây.
- Các dòng tiếp theo là nội dung. Mỗi đoạn văn là một đoạn đọc.

## 2. Chuẩn bị giọng mẫu

Giọng mẫu có sẵn trong repo là giọng của tác giả. Để đọc bằng giọng của bạn, thay 2 file sau:

1. **`giong-mau.wav`**: đoạn ghi âm giọng bạn, dài 10–20 giây.
   - Đọc tự nhiên, như khi bạn nói hoặc giảng bình thường.
   - Ghi ở nơi yên tĩnh, không có nhạc nền.
   - Bắt đầu và kết thúc ở cuối câu, không cắt giữa câu. Nếu cắt giữa câu, phần lời bị cắt có thể lọt vào file đọc ra.
   - Nên đọc luôn những từ khó, ví dụ tên riêng hoặc từ Pali, có trong tài liệu. Model học cách phát âm từ giọng mẫu.
   - Để chuyển file ghi âm (ví dụ `.m4a`) sang `.wav`, dùng lệnh sau (cần ffmpeg):

     ```bash
     ffmpeg -i ghi-am.m4a -ac 1 -ar 24000 giong-mau.wav
     ```

2. **`giong-mau.txt`**: gõ chính xác từng chữ bạn đọc trong file ghi âm.

## 3. Từ điển cách đọc (`tu-dien.txt`)

Mỗi dòng có dạng `từ gốc = cách đọc`. Dòng bắt đầu bằng `#` là ghi chú, chương trình bỏ qua.

```
vedanā = vê đa na
dukkha = đu kha
Goenka = Gô-en-ka
```

- Viết các âm tiết cách nhau bằng dấu cách. Model đọc dấu cách chuẩn hơn dấu gạch nối.
- Chương trình không phân biệt chữ hoa, chữ thường, và chỉ thay khi khớp nguyên cả từ.

## 4. Chạy trên Google Colab

1. Tải bản mới nhất ở trang [Releases](https://github.com/rilwis/gode/releases): bấm **Source code (zip)**, rồi giải nén.
   - Thư mục giải nén ra có tên kèm số phiên bản, ví dụ `gode-1.0.0`. **Đổi tên thư mục này thành `gode`**, vì notebook tìm đúng thư mục **My Drive/gode**.
   - Chép cả thư mục `gode` lên Google Drive, vào **My Drive/gode**.
2. Bỏ các file `.docx` vào `gode/input/`.
3. Mở [colab.research.google.com](https://colab.research.google.com). Vào **File → Open notebook → Upload** và chọn file `colab.ipynb`.
4. Chọn **Runtime → Change runtime type → L4 GPU**. T4 cũng chạy được nhưng chậm hơn. Không chọn TPU, vì chương trình không chạy được trên TPU.
5. Chọn **Runtime → Run all**. Khi Colab hỏi, cho phép truy cập Google Drive.

Thời gian chạy: một chương khoảng 11.000 chữ mất 20–25 phút trên T4. L4 nhanh hơn.

Để chạy thử nhanh trước khi đọc hết, đổi ô cuối thành lệnh sau. Lệnh này chỉ đọc phần 1 của chương 01:

```
!python tts.py "01_*.docx" 1
```

Gói miễn phí của Colab bị giới hạn thời gian dùng GPU. Nếu cần chạy nhiều, mua gói **Pay As You Go** (khoảng 10 USD cho 100 đơn vị tính toán). Mỗi chương tốn khoảng 0,5 đơn vị.

## 5. Kết quả

Mỗi chương được đọc thành từng phần, mỗi phần 5 đoạn:

```
output/
├── 01_Chuong_mot/
│   ├── phan-01_doan-01-05.mp3
│   ├── phan-02_doan-06-10.mp3
│   └── phan-02_doan-06-10.can-nghe-lai.txt
└── 01_Chuong_mot.mp3          file ghép đủ cả chương
```

- Chương trình dùng Whisper nghe lại từng câu. Nếu câu bị đọc thừa hoặc thiếu chữ, chương trình tự đọc lại, tối đa 5 lần.
- Nếu đọc lại 5 lần vẫn sai, chương trình ghi chú vào file `.can-nghe-lai.txt`, kèm thời điểm `[phút:giây]` để bạn nghe lại.
- **Đọc lại một phần:** xoá file mp3 của phần đó, và file `.can-nghe-lai.txt` đi kèm nếu có, rồi chạy lại. Các phần khác được giữ nguyên. File cả chương được ghép lại tự động.
- **Chạy lại sau khi sửa từ điển hoặc file Word:** xoá thư mục của chương đó và file mp3 cả chương trong `output/`, rồi chạy lại. Chương trình chỉ đọc những chương chưa có kết quả.
- Không cần tải lại trang Colab sau khi sửa file trên Drive. Chỉ cần chạy lại ô cuối.

## Tuỳ chỉnh

Các thông số nằm ở đầu file `tts.py`:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SPEED` | `0.95` | Tốc độ đọc. Số nhỏ hơn 1 đọc chậm hơn. |
| `TITLE_SPEED` | `0.6` | Tốc độ đọc tiêu đề. |
| `PAUSE_TITLE` | `1.0` | Số giây nghỉ sau tiêu đề. |
| `PAUSE_PARA` | `0.7` | Số giây nghỉ giữa các đoạn. |
| `PAUSE_SENT` | `0.25` | Số giây nghỉ giữa các câu. |
| `PART_SIZE` | `5` | Số đoạn trong mỗi phần. |

## Giấy phép

Model OmniVoice dùng giấy phép **CC BY-NC**: chỉ được dùng cho mục đích phi thương mại, không được bán file audio hay dịch vụ làm từ model này.
