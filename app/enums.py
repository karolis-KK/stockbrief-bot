from enum import StrEnum


class AssetType(StrEnum):
    STOCK = "STOCK"
    ETF = "ETF"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            value = value.strip().upper()

            for member in cls:
                if member.value == value:
                    return member

        return None