# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Nguyễn Thị Duyên   **MSSV:** 2A202603698 \
**Provider / model:** `LLM_PROVIDER=openai`, `MODEL_STRONG=gpt-4o`, `MODEL_FAST=gpt-4o-mini`

## 0. Đọc repo (mục 0.1)

1. Vì sao benchmark công bằng giữa các hệ thống? Token của các thread song song được cộng vào đâu?
2. Metadata của một trang trong `data/raw/`; `prev/next`, `links`, `symbols` dùng ở phần nào?
3. Các loại câu hỏi trong `questions.json`; loại nào bạn đoán flat RAG sẽ thua (ghi lại để đối chiếu ở mục 7)?

## 1. Khám phá corpus

| Section | Số trang |
|---|---|
| `timeline-js` | 24 |
| `timeline-react` | 21 |
| `examples` | 13 |
| `features` | 12 |
| `installing` | 10 |
| `basics` | 8 |
| `best-practices` | 7 |
| `integrations` | 6 |
| `about` | 5 |
| `graph-nexus` | 3 |
| `site` | 1 |
| **Tổng cộng** | **110** |

- **Trang dài nhất:** `graph-nexus-timeline-js-api` (41.246 ký tự).
- **Trang ngắn nhất:** `examples-teammessages` (105 ký tự).
- **Cặp trang gần trùng:** 15 cặp (Jaccard ≥ 0,5, khác section), chủ yếu giữa `timeline-js` và `timeline-react`.
- **Symbol xuất hiện nhiều nhất:** `Chart.load` (12 trang), `Chart.layout` (10 trang), `Chart.foreground` (8 trang), `Chart.options` / `Graph.neighbours` (6 trang).

**Nhận xét:** có 3 đặc điểm làm việc tìm theo từng đoạn nhỏ (*chunk-level retrieval*) gặp khó:

1. **Trùng lặp nhiều.** Hai nhánh `timeline-js` và `timeline-react` có 15 cặp gần trùng (như `handling-time`, Jaccard 0,98). Các chunk giống nhau dễ chiếm hết top-k và đẩy trang cần tìm ra ngoài.
2. **Thông tin rải ở nhiều trang.** `Chart.load`, `Chart.layout` xuất hiện ở 10–12 trang (hướng dẫn cơ bản, API reference, ví dụ), nên lấy lẻ từng chunk dễ thiếu ngữ cảnh liên kết.
3. **Độ dài trang chênh lệch lớn** (từ 105 đến hơn 41.000 ký tự), dễ mất cân bằng khi chia chunk cố định.

## 2. Chunking, BM25, flat RAG

Hai cách chia chunk trên 110 trang: `fixed` tạo **499 chunk**, `heading` (chia theo tiêu đề mục) tạo **808 chunk**.

Bảng dưới cho biết BM25 có đưa được trang đúng (`gold`) vào top-6 hay không:

| Câu hỏi | Gold page | `fixed` | `heading` |
|---|---|---|---|
| **q01** — Kiểm tra hỗ trợ WebGL | `graph-nexus-integrations-webgl` | Đủ (1/1) | Đủ (1/1) |
| **q04** — Arrangement mặc định trong circular combo | `basics-layout-basics`, `basics-combos` | Đủ (2/2) | Đủ (2/2) |
| **q09** — Combo đang mở khi chuyển sang map mode | `basics-combos`, `basics-map-mode` | Thiếu (1/2) | Thiếu (1/2) |
| **q10** — Dùng 3D view cùng map mode | `basics-map-mode`, `features-3d-view` | Thiếu (1/2) | Thiếu (1/2) |
| **q11** — Xuất PDF có cần thư viện bên thứ ba? | `about-security`, `integrations-third-party-libraries`, `features-pdf-export` | Thiếu (2/3) | **Đủ (3/3)** |
| **q18** — Thời hạn gỡ bỏ API deprecated | `installing-upgrading`, `about-deprecation-process` | Thiếu (1/2) | Thiếu (1/2) |
| **Trung bình 23 câu có gold** | — | **92,0%** | **93,5%** |

**Vì sao hai kỹ thuật sau giúp BM25?**

- **Breadcrumb (`Title > H2 > H3`).** Khi cắt tài liệu theo mục, đoạn bên dưới thường không nhắc lại chủ đề. Ví dụ mục *"Dependencies"* chỉ ghi *"None."*, không nhắc *"PDF Export"*. Gắn breadcrumb vào đầu chunk giúp BM25 vẫn thấy từ khóa của trang và của mục. Nhờ vậy ở `q11`, `heading` tìm đủ 3/3 trang, còn `fixed` sót 1 trang.
- **Tokenizer tách `camelCase` và `dotted.names`.** Tài liệu SDK viết định danh liền nhau (`GraphNexus.webGLSupport`, `setMapMode`), còn người dùng hỏi bằng ngôn ngữ thường (*"WebGL support"*, *"map mode"*). Giữ cả cụm gốc lẫn từng từ thành phần (`web`, `gl`, `support`) giúp câu hỏi thường khớp được tên hàm, mà gõ đúng tên hàm vẫn có trọng số cao.

## 3. Agentic loop

Agentic tìm một lượt, rồi để `judge` đánh giá bằng chứng: đủ thì trả lời, chưa đủ thì tìm tiếp.

| Câu | Số bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| **q01** — Kiểm tra hỗ trợ WebGL | 1 | `search` ban đầu → `judge`: `answer()` | `sufficient = True` ngay bước 1 (`context_tokens = 372`) |
| **q10** — Dùng 3D view cùng map mode | 1 | `search` ban đầu → `judge`: `search("3D view map mode compatibility")` | Không thêm được bằng chứng mới (stuck), `sufficient = False` (`context_tokens = 523`) |
| **Không có đáp án** — Flutter SDK chính thức (tương tự q24/q25) | 2 | `search` ban đầu → `search("Graph Nexus Flutter SDK")` → `search("Graph Nexus Flutter SDK")` | Lặp lại truy vấn (stuck), `sufficient = False`, trả lời `"The documentation does not cover this."` (`context_tokens = 499`) |

**So với `flat`:**

- **Số lời gọi LLM.** `flat` luôn dùng **1 lời gọi `MODEL_STRONG`** mỗi câu. `agentic` dùng thêm **mỗi bước 1 lời gọi `MODEL_FAST`** cho `judge` (1 đến tối đa 4; các ví dụ trên là 1–2), rồi **1 lời gọi `MODEL_STRONG`** để viết câu trả lời.
- **Token.** Mỗi bước `judge` gửi lại toàn bộ `evidence` cho `MODEL_FAST`, thêm khoảng 400–600 token đầu vào mỗi bước (nhiều hơn nếu mở cả trang bằng `open_page`).
- **Chi phí.** `MODEL_FAST` (`gpt-4o-mini`) rẻ hơn nhiều so với `gpt-4o`, nên phần cộng thêm thấp (trung bình ở mục 7: `agentic` $0,0026/câu, `flat` $0,0031/câu). Đổi lại, agent có tín hiệu `sufficient = False` để không bịa ở câu tài liệu không đề cập.

## 4. Compiled wiki

**Dòng `CONFLICT:` trích nguyên văn từ `data/wiki/_lint.md`** (tổng cộng 14 dòng conflict, gồm cả mâu thuẫn thật và cảnh báo nhẹ, như múi giờ ở `time` hay tính năng alpha/beta ở `versions-upgrading`):

- `- **data-loading**: CONFLICT: There is an inconsistency regarding dependencies; one source claims there are no runtime dependencies [site], while another source indicates dependencies for map mode and PDF export [graph-nexus-installing-using-graph-nexus-with-plain-javascript].`
- `- **export**: CONFLICT: Chart export is reported as "currently in beta" [graph-nexus-features-chart-export] vs. "needs no dependency" for PDF export [graph-nexus-integrations-third-party-libraries].`

**Kiểm tra trên trang gốc (`data/raw/`):** mâu thuẫn về thư viện phụ thuộc của PDF export **là có thật**.

- Trang `graph-nexus-features-pdf-export`, mục *Dependencies*, nói không cần gì: *"None. The PDF writer is built into Nexus, so there is nothing extra to install, import or load with a script tag."*
- Trang `graph-nexus-integrations-third-party-libraries` và `graph-nexus-about-security` lại nói cần thư viện bên thứ ba: *"PDF export uses PDFKit and can also use SVG-to-PDFKit"*.
- Trang `graph-nexus-installing-using-graph-nexus-with-plain-javascript` cũng nhắc *extra dependencies for map mode and PDF export*.
- Lưu ý: dòng `export` ở trên ghi nhầm nguồn của `"needs no dependency"` thành `[graph-nexus-integrations-third-party-libraries]`; câu này thực ra nằm ở `graph-nexus-features-pdf-export`. Vì vậy vẫn phải đối chiếu trang gốc.

**Chi phí index (`out/index_costs.json`):**

- Gộp **110 trang** thành **22 trang chủ đề**, loại **16 trang gần trùng**, phát hiện **14 dòng conflict**.
- **22 lời gọi LLM** (bước compile; bước `enrich` đã cache sẵn trong `out/page_notes.json`): **52.820 token vào / 11.128 token ra**, **96,1s**, ước tính **$0,2433**.

## 5. Knowledge graph

Đồ thị có **1.186 node** và **4.775 cạnh**. Ba lớp: `deterministic` (lấy bằng quy tắc), `llm` (model trích xuất), `derived` (suy ra thêm). Phần trích xuất bằng LLM cho 100 trang còn lại tốn 100 lời gọi `MODEL_STRONG`, 106.242 token vào / 62.059 token ra, $0,8862.

| Loại node / quan hệ | Số lượng | Lớp |
|---|---|---|
| **Node:** `Page` (110), `Section` (11), `Symbol` (266), `Object` (11) | 398 | `deterministic` |
| **Node:** `Feature` (213), `Option` (180), `Value` (146), `Method` (77), `Component` (65), `Library` (55), `Event` (31), `Mode` (21) | 788 | `llm` |
| **Cạnh:** `MENTIONS` (434), `LINKS_TO` (347), `MEMBER_OF` (256), `IN_SECTION` (110), `NEXT` (95) | 1.242 | `deterministic` |
| **Cạnh:** `PART_OF` (349), `CONFIGURED_BY` (341), `REQUIRES` (133), `DEFAULT_IS` (122), `INCOMPATIBLE_WITH` (40), `ALTERNATIVE_TO` (33), `IGNORES` (20), `REPLACED_BY` (16) | 1.054 | `llm` |
| **Cạnh:** `MENTIONED_IN` (1.373), `RELATED` (1.106) | 2.479 | `derived` |

**Lọc triple.** `extract_triples` chỉ giữ triple thỏa cả hai điều kiện:

1. `relation` thuộc 8 quan hệ cho phép trong `RELATIONS`.
2. Câu trích `evidence` qua được `evidence_ok()` (khớp nguyên văn, hoặc ≥ 70% số từ có trên trang gốc).

Kết quả còn **1.054 cạnh hợp lệ** ở lớp `llm`. Không tách được tỷ lệ bị loại, vì `llm_cache.jsonl` chỉ lưu key hash và output.

**3 triple hữu ích nhất:**

1. `Alpha features -[INCOMPATIBLE_WITH]-> production` (`[graph-nexus-about-alpha-beta-features]`: *"We do not support Alpha features in a production environment."*)
2. `chart -[REQUIRES]-> focus` (`[graph-nexus-about-accessibility]`: *"the chart must first be focussed. This can be done by giving the focus to Nexus element"*)
3. `Alpha features -[REPLACED_BY]-> Beta features` (`[graph-nexus-about-alpha-beta-features]`: *"Some Alpha features become Beta features once they've been developed further"*)

**1 triple sai lọt qua bộ lọc:** `map mode -[IGNORES]-> audio` (`[graph-nexus-about-accessibility]`, evidence: *"Nexus does not have built-in text-to-speech capabilities"*).

- **Vì sao lọt:** `evidence_ok()` chỉ kiểm tra câu trích có trên trang gốc (câu này có thật), **không kiểm tra câu đó có chứng minh quan hệ giữa `map mode` và `audio` hay không**.
- Tương tự, trích dẫn quá ngắn như `"Group by region"` vẫn qua ngưỡng ≥ 8 ký tự dù không hề khẳng định quan hệ `PART_OF`.

## 6. GraphRAG

*Hub cut-off* (`HUB_DEGREE = 40`): không duyệt tiếp qua các node nối với quá nhiều node khác.

**q11 — subgraph so với top-6 của `flat` (`heading`):**

- **Subgraph:** **314 node, 728 cạnh**. 6 trang được đưa vào context: `graph-nexus-features-pdf-export`, `graph-nexus-timeline-js-export`, `graph-nexus-about-security`, `graph-nexus-installing-importing-graph-nexus`, `graph-nexus-integrations-third-party-libraries`, `graph-nexus-timeline-js-api`.
- **Giống nhau:** cả hai đều có đủ **3/3 trang gold** (`features-pdf-export`, `about-security`, `integrations-third-party-libraries`).
- **Khác nhau ở 3 trang còn lại:** `flat` lấy trang tổng quan (`basics-architecture`, `graph-nexus`, `features-chart-export`); `graph` đi theo cạnh đồ thị nên lấy trang liên quan đến export/import (`timeline-js-export`, `installing-importing-graph-nexus`, `timeline-js-api`).

**Khi bỏ hub cut-off:**

- **Kích thước:** subgraph tăng từ **314 node / 728 cạnh** lên **593 node / 2.002 cạnh** (gần gấp đôi số node, gần gấp 3 số cạnh, bằng một nửa số node của cả đồ thị) vì BFS đi xuyên qua các hub như `GraphNexus`, `Chart`.
- **Câu trả lời:** top-6 trang và câu trả lời `q11` không đổi (*"Yes, PDF export in Nexus requires third-party libraries. Specifically, it requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins [graph-nexus-about-security]."*), do `textualize` vẫn xếp hạng rồi cắt còn `MAX_FACTS = 40` và `MAX_PAGES = 6`.
- **Cái giá:** duyệt thừa nhiều node/cạnh nhiễu, tốn thời gian hơn, và dễ loãng ngữ cảnh ở câu khó hơn.

## 7. Benchmark

Bảng chính từ `out/benchmark.md`:

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 18% | 0% | 2.10 | 1.0 | 52 / 79 | 0.0009 | 0 |
| flat | 86% | 93% | 1.54 | 1.0 | 1005 / 61 | 0.0031 | 0 |
| agentic | 92% | 92% | 2.55 | 2.2 | 1760 / 85 | 0.0026 | 0 |
| wiki | 38% | 83% | 1.06 | 1.0 | 967 / 26 | 0.0027 | 0 |
| graph | 84% | 71% | 1.71 | 1.0 | 2510 / 51 | 0.0068 | 0 |
| hybrid | 90% | 96% | 1.85 | 1.0 | 2700 / 58 | 0.0073 | 0 |

### 7.1. Hệ thống thắng ở từng loại câu

| Loại câu | Thắng | Dẫn chứng và lý do |
|---|---|---|
| `single_hop` (n=13) | `agentic`, `hybrid` (**96%**); `flat` 92%, `graph` 85% | `q02`: `flat`, `graph` được 0.5; `agentic`, `hybrid` được 1.0 nhờ đủ ngữ cảnh chi tiết |
| `multi_hop` (n=4), `aggregation` (n=2) | `agentic` (**100%** cả hai) | `q07`, `q18`: `flat` chỉ 0.5; vòng lặp tự đánh giá và tìm lại giúp `agentic` gom đủ thông tin từ nhiều trang |
| `cross_component` (n=3) | `graph`, `hybrid` (**100%**) | `q10` (*"Can I use the 3D view together with map mode?"*): `flat`, `agentic` **0.0**; `graph`, `hybrid` **1.0** nhờ đi theo cạnh `3D view -[INCOMPATIBLE_WITH]-> map mode` |
| `conflict` (n=1) | Hòa (**50%** cho 5 hệ thống có retrieval) | `q11`: câu trả lời chọn một phía thay vì nêu mâu thuẫn (`wiki` nói không cần thư viện; các hệ thống còn lại nói cần PDFKit) |
| `unanswerable` (n=2) | Hòa (**100%** cho 5 hệ thống có retrieval) | `q24`, `q25`: từ chối đúng; `closed_book` bịa và được **0%** |

### 7.2. Recall có giải thích được accuracy không?

**Không hoàn toàn.** `wiki` có recall **83%**, cao hơn `graph` (71%), nhưng accuracy chỉ **38%**, thấp hơn nhiều so với `graph` (84%), vì bài wiki tóm tắt làm mất chi tiết API.

Các trường hợp recall 100% mà vẫn sai:

- `wiki` ở `q01`, `q08`, `q12`, `q15`, `q17`, `q19`, `q21`: `score = 0.0`, do bài wiki không giữ đúng tên hàm/tùy chọn mà câu hỏi cần.
- `hybrid` ở `q06`: `score = 0.0` (ngữ cảnh dài ~2.700 token gây nhiễu cho generator).
- `flat`, `wiki`, `graph`, `hybrid` ở `q11`: `score = 0.5`, vì generator không tổng hợp được mâu thuẫn giữa các nguồn.

### 7.3. Điểm hoà vốn của `wiki` / `graph`

Điểm hoà vốn là số câu hỏi cần để tiền tiết kiệm được ở mỗi câu bù lại tiền dựng index:

$$N = \dfrac{\text{Chi phí index}}{\text{Chi phí/câu (baseline)} - \text{Chi phí/câu (hệ thống)}}$$

| Hệ thống | Chi phí index | Chi phí/câu | So với | Hoà vốn |
|---|---|---|---|---|
| `wiki` | $0,2433 | $0,0027 | `flat` ($0,0031) | $0{,}2433 / 0{,}0004 \approx$ **608 câu** (nhưng accuracy chỉ 38%, không đáng đổi) |
| `wiki` | $0,2433 | $0,0027 | `agentic` ($0,0026) | **Không bao giờ** (đắt hơn mỗi câu) |
| `graph` | $0,8862 | $0,0068 | `flat`, `agentic` | **Không bao giờ** |
| `hybrid` | $0,8862 | $0,0073 | `flat`, `agentic` | **Không bao giờ** |

`graph` và `hybrid` đắt hơn mỗi câu do context dài (~2.510–2.700 token vào). Chi phí dựng đồ thị chỉ nhằm đổi lấy độ chính xác cao hơn ở nhóm `cross_component`.

### 7.4. Kiểm tra tay judge: đồng ý 5/5

Mẫu: 5 câu của `hybrid`.

| Câu | Điểm | Nhận xét khi kiểm tra tay |
|---|---|---|
| `q01`, `q10`, `q18` | 1.0 | Đủ ý chính, trích dẫn đúng |
| `q11` | 0.5 | Chỉ nêu một phía (cần `PDFKit` / `SVG-to-PDFKit`), không chỉ ra mâu thuẫn với trang `PDF Export`; đúng luật chấm nhóm `conflict` |
| `q07` | 0.5 | Nêu đúng `PageRank` có xét chiều cạnh nhưng bỏ sót `eigencentrality` và `betweenness` |

**Thiên lệch có thể có:** generator và judge cùng là `gpt-4o`, nên có nguy cơ *self-preference bias* (ưu ái văn phong của chính mình, hoặc bỏ qua lỗi suy diễn mà cùng một model dễ mắc). Trên 5 mẫu này, judge bám sát đáp án chuẩn và không có dấu hiệu nương tay.

### Giới hạn của kết quả

- **Cỡ mẫu nhỏ:** chỉ **25 câu**; vài nhóm rất ít (`conflict` n=1, `aggregation` n=2, `unanswerable` n=2), nên sai lệch 1 câu làm tỷ lệ của nhóm đổi 50–100%.
- **Chạy 1 lần:** mỗi cặp (hệ thống, câu hỏi) chỉ chạy một lần, chưa tính phương sai hay khoảng tin cậy.
- **Giá token:** là **giá thực tế của OpenAI**, cấu hình trong `.env` (`gpt-4o`: $2,5 / $10; `gpt-4o-mini`: $0,15 / $0,6 mỗi 1M token vào / ra).
- **Chi phí index chưa đủ:** `out/index_costs.json` chỉ tính lời gọi chưa cache ở lần chạy cuối (bước `enrich` của `wiki` và 10 trang đầu của `graph` đã cache từ trước).

## 8. Khuyến nghị

> Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn **`agentic` RAG** làm mặc định, vì:
>
> - **Chính xác nhất:** **92%** tổng thể; **100%** ở `multi_hop`, `aggregation`, `unanswerable`; **96%** ở `single_hop`.
> - **Rẻ nhất trong các hệ thống RAG:** **$0,0026/câu** (`flat` là $0,0031).
> - **Không tốn chi phí dựng index** khi tài liệu SDK cập nhật thường xuyên.
>
> `hybrid` có recall cao nhất (**96%**) và hơn hẳn ở `cross_component` (**100%** so với 67% của `agentic`), nhưng đắt gần gấp 3 (**$0,0073/câu**) và phải trả thêm chi phí xây lại đồ thị (**$0,8862** cho 100 trang). Vì vậy tôi dùng `agentic` cho truy vấn hằng ngày, và chỉ thêm lớp đồ thị (`hybrid`) nếu sản phẩm có nhiều câu hỏi liên kết tính năng cần độ chính xác cao. `wiki` (**38%**) và `closed_book` (**18%**) không phù hợp cho tài liệu SDK vì dễ mất chi tiết API hoặc bịa thông tin.
