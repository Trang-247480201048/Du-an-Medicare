
import re
import unicodedata

DISCLAIMER = (
    "Lưu ý: Thông tin chỉ mang tính tham khảo, "
    "không thay thế việc thăm khám, chẩn đoán "
    "hoặc điều trị của bác sĩ."
)


def normalize_text(text):
    text = unicodedata.normalize(
        "NFD", str(text or "").lower()
    )

    text = "".join(
        c for c in text
        if unicodedata.category(c) != "Mn"
    )

    text = text.replace("đ", "d")
    text = re.sub(r"[^a-z0-9\s]", " ", text)

    return " ".join(text.split())


# Các dấu hiệu cần ưu tiên hướng dẫn cấp cứu.
EMERGENCY_PHRASES = (
    "dau nguc",
    "tuc nguc",
    "kho tho",
    "khong tho duoc",
    "tho khong noi",
    "ngat xiu",
    "bat tinh",
    "mat y thuc",
    "co giat",
    "liet nua nguoi",
    "meo mieng",
    "dot nhien noi kho",
    "chay mau khong cam",
    "non ra mau",
    "soc phan ve",
    "sung luoi kho tho",
    "tim tai",
    "ngung tho",
    "dau dau dot ngot du doi",
    "dau dau du doi dot ngot",
    "dot nhien yeu tay chan",
    "dot nhien yeu nua nguoi",
    "dot nhien mat thi luc",
    "noi kho dot ngot",
    "chay mau nhieu",
    "tu tu",
    "muon tu tu",
    "lu lan",
    "kho danh thuc",
    "khong danh thuc duoc",
    "sung luoi",
    "sung moi dot ngot",
    "sung hong dot ngot",
    "khong nuot duoc",
    "sap ngat",
    )


def detect_emergency(message):
    normalized = normalize_text(message)

    return any(
        re.search(
            r"\b" + re.escape(phrase) + r"\b",
            normalized
        )
        for phrase in EMERGENCY_PHRASES
    )


def emergency_reply():
    return (
        "⚠️ CẢNH BÁO AN TOÀN\n\n"
        "Nếu bạn hoặc người bệnh đang có các dấu hiệu "
        "vừa mô tả, tình trạng này có thể cần được "
        "đánh giá y tế khẩn cấp.\n\n"
        "• Hãy gọi cấp cứu 115 hoặc đến cơ sở "
        "cấp cứu gần nhất ngay.\n"
        "• Không chờ chatbot tư vấn thêm "
        "hoặc đặt lịch khám thông thường.\n"
        "• Không tự lái xe nếu đang có triệu chứng "
        "nghiêm trọng.\n\n"
        + DISCLAIMER
    )
def detect_high_fever(message):
    text = unicodedata.normalize(
        "NFD", str(message or "").lower()
    )

    text = "".join(
        c for c in text
        if unicodedata.category(c) != "Mn"
    ).replace("đ", "d")

    # Chỉ xét nhiệt độ khi có ngữ cảnh liên quan.
    if not re.search(
        r"\b(?:sot|nhiet do|than nhiet|do duoc|nhiet ke)\b",
        text
    ):
        return False

    pattern = (
        r"(?<![\w.,])([0-9]{2,3}(?:[.,][0-9]+)?)"
        r"(?:\s*(do(?:\s*[cf])?(?![a-z])"
        r"|°(?:\s*[cf])?(?![a-z])"
        r"|[cf]\b)|(?=\s*(?:[!?…;.]|$)))"
    )

    for match in re.finditer(pattern, text):
        temperature = float(
            match.group(1).replace(",", ".")
        )

        unit = (match.group(2) or "").strip()

        # Chuyển độ F sang độ C nếu cần.
        if unit.endswith("f"):
            temperature = (temperature - 32) * 5 / 9

        if temperature >= 40 and (
            unit or temperature <= 45
        ):
            return True

    return False


def high_fever_reply():
    return (
        "⚠️ CẢNH BÁO SỐT CAO\n\n"
        "Bạn đang mô tả tình trạng sốt rất cao. "
        "Hãy liên hệ cơ sở y tế để được đánh giá "
        "ngay, không chờ lịch khám thông thường.\n\n"
        "Nếu có khó thở, co giật, lú lẫn, "
        "tím tái hoặc khó đánh thức, "
        "hãy gọi cấp cứu 115 ngay.\n\n"
        "Chatbot không thể xác định nguyên nhân "
        "hoặc mức độ bệnh chỉ qua tin nhắn.\n\n"
        + DISCLAIMER
    )


def safety_reply(message):
    # Ưu tiên các dấu hiệu cấp cứu.
    if detect_emergency(message):
        return emergency_reply()

    # Sau đó kiểm tra nhiệt độ rất cao.
    if detect_high_fever(message):
        return high_fever_reply()

    return None

def append_disclaimer(reply):
    reply = str(reply or "").strip()

    if DISCLAIMER in reply:
        return reply

    return reply + "\n\n" + DISCLAIMER
