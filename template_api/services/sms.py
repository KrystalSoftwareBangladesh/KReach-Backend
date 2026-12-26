"""How a gateway counts an SMS: its encoding and number of parts."""

GSM_BASIC = frozenset(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
GSM_EXTENDED = frozenset("^{}\\[~]|€\f")


def describe(text):
    """
    A long SMS is split into linked parts of 153 (GSM-7) or 67 (Unicode)
    characters; a single one holds 160 or 70.
    """
    if all(ch in GSM_BASIC or ch in GSM_EXTENDED for ch in text):
        encoding = "GSM-7"
        units = sum(2 if ch in GSM_EXTENDED else 1 for ch in text)
        single, multi = 160, 153
    else:
        encoding = "Unicode"
        units = len(text.encode("utf-16-le")) // 2  # emoji count twice
        single, multi = 70, 67
    if not units:
        parts = 0
    elif units <= single:
        parts = 1
    else:
        parts = -(-units // multi)
    return {"characters": len(text), "encoding": encoding, "parts": parts}
