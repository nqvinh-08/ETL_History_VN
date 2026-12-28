# Sử Việt: Thiết kế cơ sở dữ liệu

Dec 24, 2026 · @vinh

Cơ sở dữ liệu gồm 37 bảng, chia 7 nhóm, thiết kế theo BRD v3.0. Trục chính là Sự kiện lịch sử: mã sự kiện cố định, nội dung lưu theo từng phiên bản.

## Sơ đồ tổng thể

Đường nối là quan hệ khóa ngoại; chi tiết 1–N và N–N ở bảng quan hệ phía dưới. PK là khóa chính, FK là khóa ngoại.

*Diagram: Nội dung lịch sử xoay quanh phiên bản sự kiện (nội dung lịch sử · 15 bảng)*

+ events · mã sự kiện cố định
+ event\_versions (highlighted) · nội dung, niên đại, duyệt
+ periods · khớp theo năm, không FK
+ event\_version\_figures · bảng nối
+ event\_version\_media · bảng nối
+ event\_version\_sources · trích dẫn, số trang
+ event\_version\_places · bảng nối
+ place\_names · tên cũ, tên mới
+ figures · nhân vật
+ media\_assets · ảnh, sơ đồ, video
+ sources · sách, ấn bản, quyền dùng
+ places · địa danh, tọa độ ghim
+ place\_admin\_units · đối chiếu địa giới
+ admin\_units · tỉnh, thành từng lớp
+ boundary\_layers · lớp 64, 63, 34
+ events — event\_versions
+ event\_versions — event\_version\_figures, event\_version\_media, event\_version\_sources, event\_version\_places
+ event\_version\_figures — figures
+ event\_version\_media — media\_assets
+ event\_version\_sources — sources
+ event\_version\_places — places
+ media\_assets — sources
+ places — place\_admin\_units
+ place\_admin\_units — admin\_units
+ admin\_units — boundary\_layers
+ places — place\_names

*Diagram: Học tập, tài khoản, vận hành: bảng con thụt dưới bảng cha (học tập, tài khoản, vận hành · 22 bảng)*

+ lessons · mã bài học
+ lesson\_versions · FK periods
+ lesson\_version\_events · FK events
+ lesson\_version\_media · FK media\_assets
+ quizzes · bài trắc nghiệm
+ quiz\_versions · phiên bản đề
+ quiz\_version\_questions · FK question\_versions
+ questions · FK events
+ question\_versions · đề bài, lời giải
+ question\_options · phương án, đáp án
+ question\_version\_media · FK media\_assets
+ question\_version\_sources · FK sources
+ users · Thành viên, Admin
+ auth\_tokens · xác minh, khôi phục
+ favorites · FK events
+ quiz\_attempts · FK quiz\_versions, sessions
+ attempt\_answers · FK question\_versions
+ attempt\_selected\_options · FK question\_options
+ error\_reports · FK event\_versions
+ visit\_sessions · phiên ẩn danh
+ event\_views · FK events
+ content\_review\_logs · nhật ký duyệt, FK users
+ lessons — lesson\_versions, quizzes
+ lesson\_versions — lesson\_version\_events, lesson\_version\_media
+ quizzes — quiz\_versions
+ quiz\_versions — quiz\_version\_questions
+ questions — question\_versions
+ question\_versions — question\_options, question\_version\_media, question\_version\_sources
+ users — auth\_tokens, favorites, quiz\_attempts, error\_reports
+ quiz\_attempts — attempt\_answers
+ attempt\_answers — attempt\_selected\_options
+ visit\_sessions — event\_views

## 1. Tài khoản và yêu thích

Khách không có dòng nào trong các bảng này; mục Đã lưu của Khách nằm trên trình duyệt (D-11).

### users

Lưu tài khoản Thành viên và Admin.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | uuid | PK | Mã tài khoản |
| email | varchar(255) | UNIQUE, NOT NULL | Đăng nhập, khôi phục |
| password\_hash | varchar(255) | NOT NULL | Mật khẩu đã băm |
| role | varchar(10) | member, admin; mặc định member | Phân quyền (đăng ký không tạo được Admin) |
| status | varchar(12) | pending, active, restricted | Trạng thái truy cập |
| nickname | varchar(50) | NULL | Bí danh hiển thị, tách khỏi email |
| leaderboard\_consent | boolean | mặc định false | Đồng ý công bố bí danh (BR-23) |
| email\_verified\_at | timestamptz | NULL | Thời điểm xác minh |
| created\_at, updated\_at | timestamptz | NOT NULL | Thời điểm tạo, sửa |

### auth\_tokens

Lưu mã xác minh email và mã khôi phục mật khẩu dùng một lần.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | uuid | PK | Mã bản ghi |
| user\_id | uuid | FK users | Tài khoản được cấp |
| purpose | varchar(10) | verify, reset | Loại mã |
| token\_hash | varchar(255) | UNIQUE | Bản băm của mã |
| expires\_at | timestamptz | NOT NULL | Hạn dùng |
| used\_at | timestamptz | NULL | Đã dùng lúc nào |

### favorites

Lưu danh sách sự kiện yêu thích của tài khoản.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| user\_id | uuid | PK, FK users | Người lưu |
| event\_id | bigint | PK, FK events | Sự kiện được lưu; khóa ghép chống trùng khi hợp nhất |
| created\_at | timestamptz | NOT NULL | Thời điểm lưu |

## 2. Sự kiện, thời kỳ, nhân vật

Sự kiện tách làm hai bảng: `events` giữ mã không đổi, `event_versions` giữ nội dung qua từng lần sửa và duyệt.

### events

Danh mục mã sự kiện, là điểm tham chiếu cho yêu thích và lượt xem.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Khóa nội bộ |
| code | varchar(40) | UNIQUE, NOT NULL | Mã sự kiện (`EV_<BC\|AD><năm>_<SHA1>`), giữ nguyên khi đổi lớp địa giới |
| is\_featured | boolean | mặc định false | Sự kiện nổi bật trên Trang chủ (BR-11) |
| created\_at | timestamptz | NOT NULL | Thời điểm tạo |

### event\_versions

Nội dung từng phiên bản của sự kiện và trạng thái duyệt.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã phiên bản |
| event\_id | bigint | FK events | Thuộc sự kiện nào |
| version\_no | int | UNIQUE cùng event\_id | Số phiên bản |
| status | varchar(10) | draft, pending, published, hidden | Nháp, Chờ duyệt, Đã xuất bản, Ẩn |
| title | varchar(255) | NOT NULL | Tên sự kiện |
| summary | text |  | Tóm tắt cho thẻ xem nhanh |
| content | text |  | Diễn biến chi tiết |
| start\_year, start\_month, start\_day | int | NULL được; năm TCN ghi số âm | Bắt đầu, để sắp xếp và lọc |
| end\_year, end\_month, end\_day | int | NULL được | Kết thúc, nếu sự kiện kéo dài |
| date\_text | varchar(120) |  | Cách ghi niên đại đúng như nguồn |
| date\_certainty | varchar(12) | exact, approximate, unknown | Độ chắc chắn của niên đại |
| created\_by | uuid | FK users | Người soạn |
| created\_at, published\_at | timestamptz |  | Thời điểm soạn, công bố |

### periods

Danh mục Thời kỳ trên trục thời gian. Sự kiện thuộc thời kỳ nào được tính bằng khoảng năm giao nhau, không cần bảng nối.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | int | PK | Mã thời kỳ |
| name | varchar(120) | UNIQUE | Tên thời kỳ |
| start\_year, end\_year | int | NOT NULL | Khoảng năm của thời kỳ |
| sort\_order | int | NOT NULL | Thứ tự hiển thị và trình chiếu |

### figures

Danh mục nhân vật lịch sử, dùng để gợi ý sự kiện liên quan (BR-12).

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã nhân vật |
| name | varchar(150) | NOT NULL | Tên nhân vật |
| description | text |  | Mô tả ngắn |

### event\_version\_figures

Nối phiên bản sự kiện với nhân vật (nhiều–nhiều).

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| event\_version\_id | bigint | PK, FK event\_versions | Phiên bản sự kiện |
| figure\_id | bigint | PK, FK figures | Nhân vật |
| role\_note | varchar(150) |  | Vai trò trong sự kiện |

## 3. Địa danh và địa giới 64/63/34

Địa danh theo tư liệu được tách khỏi tỉnh, thành của từng lớp. Đổi lớp chỉ đổi phép đối chiếu, không sửa tên gốc.

### places

Danh mục địa danh và tọa độ ghim.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã địa danh |
| source\_name | varchar(200) | NOT NULL | Tên theo tư liệu |
| latitude, longitude | decimal(9,6) | NULL được | Vị trí ghim; NULL nghĩa là chưa đủ căn cứ định vị |
| location\_note | text |  | Căn cứ định vị, giải thích chênh lệch vị trí |

### place\_names

Tên cũ, tên mới và tên khác của địa danh để tìm kiếm (BR-04).

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã bản ghi |
| place\_id | bigint | FK places | Địa danh |
| name | varchar(200) | NOT NULL | Tên gọi |
| name\_type | varchar(10) | old, current, alias | Loại tên |

### event\_version\_places

Nối sự kiện với địa danh (nhiều–nhiều). Sự kiện không có dòng nào, hoặc chỉ nối địa danh thiếu tọa độ, là sự kiện chưa có ghim.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| event\_version\_id | bigint | PK, FK event\_versions | Phiên bản sự kiện |
| place\_id | bigint | PK, FK places | Địa danh |
| name\_in\_source | varchar(200) |  | Cách nguồn gọi nơi này trong sự kiện |

### boundary\_layers

Ba lớp địa giới 64, 63, 34 và mốc tham chiếu của từng lớp (D-13).

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | int | PK | Mã lớp |
| code | varchar(5) | UNIQUE: 64, 63, 34 | Tên lớp |
| reference\_date | date | NULL đến khi xác minh | Mốc tham chiếu |
| note | text |  | Căn cứ của mốc |

### admin\_units

Tỉnh, thành phố thuộc từng lớp địa giới.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã đơn vị |
| layer\_id | int | FK boundary\_layers | Thuộc lớp nào |
| name | varchar(100) | UNIQUE cùng layer\_id | Tên tỉnh, thành |
| region | varchar(20) | north, central, south | Lọc theo vùng miền |
| geometry\_ref | varchar(255) |  | Đường dẫn hoặc mã vùng trong tệp GeoJSON |

### place\_admin\_units

Đối chiếu địa danh với tỉnh, thành ở từng lớp.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| place\_id | bigint | PK, FK places | Địa danh |
| admin\_unit\_id | bigint | PK, FK admin\_units | Tỉnh, thành tương ứng |
| status | varchar(12) | verified, need\_check | Ghi “cần xác minh” khi thiếu căn cứ |
| source\_id | bigint | FK sources, NULL được | Nguồn làm căn cứ |
| note | text |  | Ghi chú sáp nhập, chia tách |

## 4. Nguồn và tư liệu

Nguồn và quyền sử dụng được lưu riêng để một tư liệu bị thu hồi thì ngừng hiện ở mọi nơi.

### sources

Thông tin thư mục của sách, giáo trình, trang web.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã nguồn |
| title | varchar(300) | NOT NULL | Tên tài liệu |
| authors, publisher | varchar(300) |  | Tác giả, nhà xuất bản |
| edition | varchar(100) | NULL nếu chưa rõ | Ấn bản; chưa rõ thì hiện “cần xác minh” |
| published\_year | int |  | Năm xuất bản |
| url | text |  | Liên kết nếu có |
| usage\_scope | varchar(20) | citation\_only, display, unknown | Phạm vi được dùng (D-01) |

### event\_version\_sources

Trích dẫn: sự kiện lấy từ trang nào của nguồn nào.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã trích dẫn |
| event\_version\_id | bigint | FK event\_versions | Phiên bản sự kiện |
| source\_id | bigint | FK sources | Nguồn |
| printed\_page | varchar(30) |  | Số trang in |
| file\_page | int |  | Vị trí trang trong tệp PDF |
| verified | boolean | mặc định false | Đã đối chiếu trang hay chưa |

### media\_assets

Kho ảnh, sơ đồ, video.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã tư liệu |
| media\_type | varchar(10) | image, diagram, video | Loại tệp |
| nature | varchar(12) | original, illustration | Tư liệu gốc hay hình minh họa |
| url | text | NOT NULL | Đường dẫn tệp hoặc video |
| caption | text |  | Chú thích |
| alt\_text | text |  | Mô tả thay thế |
| source\_id | bigint | FK sources | Xuất xứ |
| rights\_basis | text | bắt buộc khi công bố | Căn cứ sử dụng (BR-17) |
| status | varchar(10) | draft, approved, withdrawn | Duyệt hoặc thu hồi |
| expires\_at | date | NULL được | Hạn dùng (rủi ro R-03) |

### event\_version\_media

Gắn tư liệu vào phiên bản sự kiện.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| event\_version\_id | bigint | PK, FK event\_versions | Phiên bản sự kiện |
| media\_id | bigint | PK, FK media\_assets | Tư liệu; video do người phụ trách chọn |
| sort\_order | int |  | Thứ tự hiển thị |

## 5. Bài học và trắc nghiệm

Bài học, câu hỏi và đề đều có phiên bản, nên sửa nội dung không làm đổi điểm của lượt đã nộp.

### lessons

Danh mục mã bài học, dùng để tính tiến độ.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã bài học |
| code | varchar(20) | UNIQUE | Mã hiển thị |

### lesson\_versions

Nội dung từng phiên bản bài học.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã phiên bản |
| lesson\_id | bigint | FK lessons | Bài học |
| version\_no | int | UNIQUE cùng lesson\_id | Số phiên bản |
| period\_id | int | FK periods | Thời kỳ, để tính tiến độ theo kỳ |
| title | varchar(255) | NOT NULL | Tên bài |
| objective, content | text |  | Mục tiêu và nội dung |
| status | varchar(10) | draft, pending, published, hidden | Trạng thái duyệt |

### lesson\_version\_events

Nối bài học với sự kiện.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| lesson\_version\_id | bigint | PK, FK lesson\_versions | Bài học |
| event\_id | bigint | PK, FK events | Sự kiện; trỏ mã để luôn mở bản đang công khai |
| sort\_order | int |  | Thứ tự |

### lesson\_version\_media

Gắn ảnh, video vào bài học (BR-07).

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| lesson\_version\_id | bigint | PK, FK lesson\_versions | Bài học |
| media\_id | bigint | PK, FK media\_assets | Tư liệu |
| sort\_order | int |  | Thứ tự |

### questions

Danh mục mã câu hỏi.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã câu hỏi |
| event\_id | bigint | FK events, NULL được | Sự kiện cần ôn khi làm sai |

### question\_versions

Nội dung câu hỏi và lời giải theo phiên bản.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã phiên bản |
| question\_id | bigint | FK questions | Câu hỏi |
| version\_no | int | UNIQUE cùng question\_id | Số phiên bản |
| stem | text | NOT NULL | Đề bài |
| explanation | text | bắt buộc khi công bố | Lời giải |
| status | varchar(10) | draft, pending, published, hidden | Chỉ lấy câu đã công bố |

### question\_options

Các phương án trả lời.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã phương án |
| question\_version\_id | bigint | FK question\_versions | Câu hỏi |
| content | text | NOT NULL | Nội dung phương án |
| is\_correct | boolean | NOT NULL | Đáp án đúng; một câu có thể nhiều đáp án |
| sort\_order | int |  | Thứ tự |

### question\_version\_media

Ảnh dùng trong câu hỏi.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| question\_version\_id | bigint | PK, FK question\_versions | Câu hỏi |
| media\_id | bigint | PK, FK media\_assets | Tư liệu; bị thu hồi thì loại câu khỏi lượt mới |

### question\_version\_sources

Căn cứ cho đáp án.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| question\_version\_id | bigint | PK, FK question\_versions | Câu hỏi |
| source\_id | bigint | PK, FK sources | Nguồn |
| printed\_page | varchar(30) |  | Trang cần mở lại |

### quizzes

Danh mục bài trắc nghiệm.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã bài trắc nghiệm |
| lesson\_id | bigint | FK lessons, NULL được | Thuộc bài học nào; NULL là đề theo phạm vi |

### quiz\_versions

Phiên bản đề, là thứ một lượt học giữ cố định.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã phiên bản đề |
| quiz\_id | bigint | FK quizzes | Bài trắc nghiệm |
| version\_no | int | UNIQUE cùng quiz\_id | Số phiên bản |
| title | varchar(255) | NOT NULL | Tên đề |
| time\_limit\_seconds | int | NULL được | Thời hạn làm bài |
| status | varchar(10) | draft, pending, published, hidden | Trạng thái duyệt |

### quiz\_version\_questions

Danh sách câu hỏi của một phiên bản đề.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| quiz\_version\_id | bigint | PK, FK quiz\_versions | Đề |
| question\_version\_id | bigint | PK, FK question\_versions | Đúng phiên bản câu hỏi |
| sort\_order | int | NOT NULL | Thứ tự câu |

## 6. Lượt làm bài

Mỗi lần nhận đề là một dòng, kể cả của Khách và lượt bỏ dở, để tính đúng KPI-02.

### quiz\_attempts

Lượt học; cũng là lịch sử học tập của Thành viên.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | uuid | PK | Mã lượt; gửi lại cùng mã không tạo kết quả mới |
| quiz\_version\_id | bigint | FK quiz\_versions | Phiên bản đề đã giao |
| user\_id | uuid | FK users, NULL với Khách | Chủ lượt; không gán lại cho người đăng nhập sau |
| session\_id | uuid | FK visit\_sessions | Phiên truy cập |
| status | varchar(12) | in\_progress, submitted, timed\_out, abandoned | Trạng thái lượt |
| started\_at, deadline\_at, submitted\_at | timestamptz |  | Bắt đầu, hạn, nộp |
| correct\_count, valid\_count | int |  | Số câu đúng trên số câu hợp lệ |
| score\_percent | decimal(5,2) | NULL nếu không còn câu hợp lệ | Điểm theo D-05 |
| ranking\_eligible | boolean |  | Có được xét xếp hạng |

### attempt\_answers

Kết quả chấm từng câu trong lượt.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| attempt\_id | uuid | PK, FK quiz\_attempts | Lượt học |
| question\_version\_id | bigint | PK, FK question\_versions | Câu hỏi |
| is\_correct | boolean | NULL trước khi chấm | Đúng trọn bộ hay không |
| excluded\_reason | text | NULL nếu câu hợp lệ | Lý do loại câu khỏi mẫu số |

### attempt\_selected\_options

Các phương án người học đã chọn.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| attempt\_id | uuid | PK, FK attempt\_answers | Lượt học |
| question\_version\_id | bigint | PK, FK attempt\_answers | Câu hỏi |
| option\_id | bigint | PK, FK question\_options | Phương án đã chọn |

## 7. Báo sai, duyệt nội dung, thống kê

### error\_reports

Phiếu báo sai sót và kết luận của Admin.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã phiếu |
| tracking\_code | varchar(20) | UNIQUE | Mã để tra kết luận |
| event\_version\_id | bigint | FK event\_versions | Đúng bản bị báo sai |
| reporter\_id | uuid | FK users, NULL với Khách | Người gửi, giữ kín |
| description, evidence | text | NOT NULL | Chi tiết nghi sai và căn cứ |
| status | varchar(12) | new, need\_info, fixed, kept, duplicate, processed | Trạng thái; bản đơn giản chỉ cần new, processed |
| duplicate\_of\_id | bigint | FK error\_reports | Phiếu trùng |
| resolution\_note | text |  | Lý do sửa hoặc giữ nguyên |
| fixed\_version\_id | bigint | FK event\_versions | Bản đã sửa và công bố |
| handled\_by, handled\_at | uuid, timestamptz | FK users | Người và lúc xử lý |
| created\_at | timestamptz | NOT NULL | Lúc gửi |

### content\_review\_logs

Nhật ký soạn, duyệt, ẩn, thu hồi nội dung (D-03).

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã dòng |
| entity\_type | varchar(20) | event, lesson, question, quiz, media, place, user | Loại đối tượng |
| entity\_id | varchar(40) | không đặt FK | Mã phiên bản hoặc đối tượng |
| action | varchar(12) | edit, submit, approve, return, publish, hide, withdraw | Thao tác |
| actor\_id | uuid | FK users | Người thực hiện |
| reason | text |  | Lý do, căn cứ |
| created\_at | timestamptz | NOT NULL | Thời điểm |

### visit\_sessions

Phiên truy cập ẩn danh cho KPI-01 và KPI-03.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | uuid | PK | Mã phiên, không gắn tài khoản |
| started\_at, last\_activity\_at | timestamptz | NOT NULL | Bắt đầu, hoạt động cuối |
| active\_seconds | int | mặc định 0 | Thời gian có thao tác |
| is\_bot, is\_admin | boolean | mặc định false | Để loại khỏi thống kê |

### event\_views

Mỗi lần mở trang chi tiết hợp lệ; trỏ vào ghim không ghi.

| Cột | Kiểu | Khóa / ràng buộc | Dùng làm gì |
| --- | --- | --- | --- |
| id | bigint | PK | Mã lượt xem |
| session\_id | uuid | FK visit\_sessions | Phiên |
| event\_id | bigint | FK events | Sự kiện được xem |
| viewed\_at | timestamptz | NOT NULL | Thời điểm |

## Quan hệ giữa các bảng

Quan hệ 1–N đặt khóa ngoại ở phía N; quan hệ N–N đi qua bảng nối.

| Quan hệ | Loại | Qua khóa / bảng nối | Ý nghĩa |
| --- | --- | --- | --- |
| events – event\_versions | 1–N | event\_id | Một mã, nhiều bản; chỉ một bản công khai |
| event\_versions – places | N–N | event\_version\_places | Một sự kiện nhiều nơi, một nơi nhiều sự kiện |
| event\_versions – figures | N–N | event\_version\_figures | Gợi ý theo nhân vật |
| event\_versions – sources | N–N | event\_version\_sources | Trích dẫn kèm số trang |
| event\_versions – media\_assets | N–N | event\_version\_media | Ảnh, video của sự kiện |
| sources – media\_assets | 1–N | source\_id | Xuất xứ tư liệu |
| places – place\_names | 1–N | place\_id | Tên cũ, tên mới |
| places – admin\_units | N–N | place\_admin\_units | Đối chiếu qua ba lớp |
| boundary\_layers – admin\_units | 1–N | layer\_id | Mỗi lớp có bộ tỉnh riêng |
| periods – lesson\_versions | 1–N | period\_id | Tiến độ theo thời kỳ |
| periods – event\_versions | tính toán | so khoảng năm | Sự kiện có thể thuộc hai thời kỳ |
| lessons – lesson\_versions | 1–N | lesson\_id | Phiên bản bài học |
| lesson\_versions – events | N–N | lesson\_version\_events | Bài học dùng nhiều sự kiện |
| lesson\_versions – media\_assets | N–N | lesson\_version\_media | Ảnh trong bài |
| lessons – quizzes | 1–N | lesson\_id (tùy chọn) | Bài trắc nghiệm của bài học |
| quizzes – quiz\_versions | 1–N | quiz\_id | Phiên bản đề |
| quiz\_versions – question\_versions | N–N | quiz\_version\_questions | Câu hỏi trong đề |
| events – questions | 1–N | event\_id (tùy chọn) | Nội dung cần ôn |
| questions – question\_versions | 1–N | question\_id | Phiên bản câu hỏi |
| question\_versions – question\_options | 1–N | question\_version\_id | Phương án |
| question\_versions – media\_assets | N–N | question\_version\_media | Ảnh của câu hỏi |
| question\_versions – sources | N–N | question\_version\_sources | Căn cứ đáp án |
| quiz\_versions – quiz\_attempts | 1–N | quiz\_version\_id | Các lượt làm cùng một đề |
| users – quiz\_attempts | 1–N | user\_id (tùy chọn) | Lịch sử học |
| quiz\_attempts – attempt\_answers | 1–N | attempt\_id | Kết quả từng câu |
| attempt\_answers – question\_options | N–N | attempt\_selected\_options | Lựa chọn đã gửi |
| users – events | N–N | favorites | Yêu thích |
| users – auth\_tokens | 1–N | user\_id | Xác minh, khôi phục |
| event\_versions – error\_reports | 1–N | event\_version\_id | Báo sai trên đúng bản |
| visit\_sessions – event\_views | 1–N | session\_id | Lượt xem trong phiên |
| visit\_sessions – quiz\_attempts | 1–N | session\_id | Lượt học trong phiên |
| events – event\_views | 1–N | event\_id | Đếm lượt xem theo sự kiện |

### Ràng buộc cần cài trong cơ sở dữ liệu

1. Mỗi sự kiện, bài học, câu hỏi, đề chỉ có một phiên bản `published`: chỉ mục duy nhất có điều kiện.
2. Phiên bản đã công bố không sửa trực tiếp; sửa thì tạo phiên bản mới.
3. Lượt đã nộp không chấm lại khi nội dung đổi.
4. `latitude` và `longitude` cùng có giá trị hoặc cùng NULL.
5. Phương án được chọn phải thuộc đúng câu hỏi trong `attempt_answers`: khóa ngoại ghép.

### Không cần bảng riêng

| Chức năng | Cách lấy dữ liệu |
| --- | --- |
| Tiến độ học tập (BR-22) | Đếm bài học khác nhau có ít nhất một lượt đã chốt hợp lệ, chia cho số bài đủ điều kiện của thời kỳ |
| Bảng xếp hạng (BR-23) | Lượt hợp lệ đầu tiên của mỗi người trên cùng phiên bản đề |
| Sự kiện cùng địa danh, liên quan (BR-12, BR-13) | Truy vấn qua địa danh, nhân vật, thời kỳ |
| Ba KPI (BR-25) | Tính từ visit\_sessions và quiz\_attempts |

## Điểm cần chốt

Thiết kế giả định dùng PostgreSQL vì BRD không nêu hệ quản trị cơ sở dữ liệu. Các điểm sau ảnh hưởng đến thiết kế và cần xác nhận.

| Điểm | Vấn đề | Thiết kế đang chọn |
| --- | --- | --- |
| D-05 | Quy tắc đúng trọn bộ chờ giảng viên xác nhận | Lưu từng phương án đã chọn, nên đổi quy tắc vẫn tính lại được |
| D-13 | Chưa có mốc tham chiếu của ba lớp | `reference_date` để NULL |
| D-08 | Phạm vi 25 chức năng chờ xác nhận | Có đủ bảng cho phần cài đặt; xếp hạng chỉ cần cột và truy vấn |
| R-03 so với mục 4.3 | R-03 nói tính lại điểm nếu cần, mục 4.3 yêu cầu giữ lịch sử đã chốt | Giữ nguyên lượt đã chốt |
| R-05, BR-25 | Chưa định nghĩa thời gian không hoạt động để kết thúc phiên | Cần chốt một ngưỡng trước khi đo KPI-03 |

---

## Kiến trúc Schema trong hệ thống ETL thực tế

Trong PostgreSQL, cơ sở dữ liệu được chia thành các schema theo đúng luồng xử lý dữ liệu:

| Schema | Vai trò | Đối tượng sử dụng |
| --- | --- | --- |
| `raw` | Lưu dữ liệu thô trích xuất từ PDF và nhật ký chạy ETL (checksum, trang gốc, bảng biểu JSON, log lỗi). | Pipeline ETL (`etl/`), kiểm tra lỗi & truy vết nguồn |
| `dbt_seeds` | Dữ liệu danh mục tĩnh nạp từ `dbt/seeds/*.csv` (`periods`, `places`, `figures`, `event_catalog`, `chapters`). | dbt models & từ điển tham chiếu |
| `dbt_staging` | Làm sạch và chuẩn hóa bước đầu từ `raw.document_pages` (`stg_pdf__pages`). | dbt intermediate |
| `dbt_intermediate` | Tách câu, bắt mốc năm, đối chiếu từ khóa với `event_catalog` (`int_sentences`, `int_year_mentions`, `int_events_matched`). | dbt marts |
| `dbt_marts` | Bảng tổng hợp sự kiện và hàng đợi đối chiếu (`publish_events`, `review_queue`). | Người biên tập rà soát bằng chứng |
| `app` | **Schema dữ liệu cuối cùng** phục vụ Web App, API và BI/Superset. | Ứng dụng web, API, Superset |

### Chi tiết các bảng trong schema `raw` (bổ sung cho ETL đa PDF)

1. `raw.pdf_documents`: Quản lý từng file PDF nguồn (`file_name`, `file_path`, `file_hash` SHA-256 `UNIQUE`, `source_id` trỏ sang `app.sources`, `page_count`, `adapter_name`, `status`, `last_processed_at`). Dùng để phát hiện file mới, file cập nhật hoặc bỏ qua file không đổi.
2. `raw.document_pages`: Lưu nội dung từng trang của từng PDF (`document_id`, `file_page`, `printed_page`, `printed_page_label`, `body`, `footnotes`, `tables_json`), khóa duy nhất `(document_id, file_page)`.
3. `raw.etl_runs`: Nhật ký tổng hợp mỗi lần chạy ETL (`started_at`, `finished_at`, `status`, `total_files`, `processed_files`, `skipped_files`, `failed_files`, `records_extracted`, `records_loaded`, `records_skipped`, `error_summary`).
4. `raw.etl_file_logs`: Nhật ký chi tiết từng file PDF trong mỗi `run_id` (`file_hash`, `adapter_name`, `status`, `pages_total`, `pages_extracted`, `tables_extracted`, `records_extracted`, `records_loaded`, `records_skipped`, `error_stage`, `error_message`).
5. `raw.pdf_pages`: Bảng cũ (`printed_page PK`) giữ lại để tương thích ngược.

### Quy tắc vận hành ETL trên schema `app`

1. **Dữ liệu cuối cùng và trạng thái `draft`**:
   - `app` là schema dữ liệu cuối cùng. Tuy nhiên, mọi sự kiện do ETL nạp vào `app.event_versions` đều ở trạng thái `draft` (nháp) để người biên tập đối chiếu với tài liệu gốc trước khi chuyển sang `published`.
   - Khi chạy lại ETL (kể cả với `--force`), hệ thống **không bao giờ ghi đè** các `event_versions` đã rời khỏi trạng thái `draft` (`pending`, `published`, `hidden`).
2. **Cách hoạt động của `app.periods` (Thời kỳ)**:
   - `app.periods` là bảng danh mục chuẩn được nạp từ [dbt/seeds/periods.csv](dbt/seeds/periods.csv), **không trích xuất tự động từ câu văn trong PDF**.
   - Theo thiết kế, sự kiện thuộc thời kỳ nào được xác định bằng phép giao khoảng năm (`event_versions.start_year BETWEEN periods.start_year AND periods.end_year`), không cần bảng nối.
   - Khi mở rộng sang các tập sách mới (như Tập 2 trở đi, sau năm 1000), cần bảo đảm `dbt/seeds/periods.csv` có đủ các thời kỳ tương ứng để truy vấn theo thời kỳ không bị trống.
3. **Truy xuất nguồn và chống trùng lặp**:
   - Mỗi file PDF được tạo một bản ghi riêng trong `app.sources` (định danh theo `file_hash`, không gộp chỉ vì trùng `title`).
   - Mọi sự kiện đều giữ liên kết nguồn trong `app.event_version_sources` gồm `source_id`, `printed_page` (số trang in) và `file_page` (số trang trong file PDF).
   - Các bảng `app.events(code)`, `app.event_versions(event_id, version_no)` và bảng nối đều dùng ràng buộc duy nhất + `ON CONFLICT` nên chạy lại hoặc thêm PDF mới không tạo dữ liệu trùng.

### Bằng chứng nguồn và bản nháp Giai đoạn 4

- `raw.source_passages` lưu các đoạn lấy từ `body`, kèm `document_id`, hash phiên bản PDF, mục/chương, trang in và trang file. Khi `chapters.csv` có `file_name_pattern` khớp tài liệu, khoảng trang in trong seed là căn cứ chương; nếu không khớp thì dùng heading trích xuất. Chú thích cuối trang không được đưa vào bằng chứng; phiên bản bằng chứng cũ được giữ lại khi PDF thay đổi.
- `raw.llm_generation_cache` lưu JSON theo hash nhà cung cấp, model, prompt và đầu vào để lần chạy lại không gọi mô hình lần nữa.
- `app.content_drafts` lưu bài sự kiện hoặc nhân vật với trạng thái mặc định `needs_review`; chưa nối vào luồng web và không tự xuất bản.
- `app.content_draft_claims` lưu từng ý; `app.content_draft_claim_sources` lưu ID bằng chứng và khoảng ký tự của trích dẫn nguyên văn, không sao chép đoạn nguồn vào nội dung bài.
- Mọi số năm khác NULL phải xuất hiện trong trích dẫn đã kiểm chứng. Sự kiện không có năm được giữ `start_year`/`end_year` NULL và có thể lưu `period_text`.
- `GeminiAPIClient` đọc `GEMINI_API_KEY` hoặc tên biến tương thích repo `API_KEY_GEMINI` qua cấu hình `.env`; `allow_network` mặc định tắt để không phát sinh chi phí ngoài ý muốn. Chỉ bật sau khi được duyệt; việc chuẩn bị bằng chứng và kiểm tra citation chạy offline.

### Chênh lệch schema cần quyết định trước khi hợp nhất

| Thành phần | Mô hình sản phẩm ở trên | Định nghĩa hiện chạy trong ETL | Đối chiếu cần giữ |
| --- | --- | --- | --- |
| Bằng chứng | `event_version_sources` là citation sản phẩm | `raw.source_passages` lưu đoạn theo hash/chương/trang; `event_version_sources` lưu trang cho event | Giữ cả nguồn gốc PDF và citation đã duyệt; không chuyển nguyên văn dài lên web |
| Duyệt | Nội dung/version có trạng thái sản phẩm | `verification_status`, `has_conflict`, trạng thái của citations/timelines được tạo qua migrations | Điều kiện công bố phải là `status='published'` và `verification_status='verified'`, không có conflict |
| Alias | `place_names` được mô tả; alias nhân vật/sự kiện chưa liệt kê | Migration 004 thêm `app.figure_aliases` và `app.event_aliases`, có nguồn và trạng thái duyệt | Quyết định chuẩn hóa tất cả alias vào mô hình sản phẩm và cách xử lý tên trùng |
| Bản nháp LLM | Chưa có các bảng này trong schema sản phẩm | `raw.llm_generation_cache`, `app.content_drafts`, `app.content_draft_claims`, `app.content_draft_claim_sources` | Giữ ở vùng biên tập; chỉ chuyển nội dung đã duyệt qua workflow rõ ràng |
| Raw và log | Không nằm trong sơ đồ sản phẩm | `raw.pdf_documents`, `raw.document_pages`, passage, run/file logs | Xác định retention, quyền truy cập và phạm vi backup |
| Seeds/dbt | Danh mục sản phẩm là dữ liệu tham chiếu | `dbt/seeds` là input của đối sánh/coverage; `app.periods` được seed cho ETL | Chọn một nguồn chuẩn cho danh mục và định nghĩa quy trình cập nhật |

Đây là bảng chênh lệch định hướng, chưa phải migration gộp cuối cùng. Không xóa schema hay dữ liệu hiện có cho tới khi chủ dự án chọn Python, dbt hoặc cách phối hợp làm đường chuẩn.
