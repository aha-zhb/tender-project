"""
智标AI招投标系统 - Token计数器
"""

import re
from typing import List


class TokenCounter:
    """Token计数器"""

    # 常见的中文标点符号
    CHINESE_PUNCTUATION = set("，。！？；：、""''（）【】《》——…·")

    @staticmethod
    def count(text: str) -> int:
        """
        计算token数量（估算）

        简化估算规则：
        - 中文：约1.5字符/token
        - 英文/数字：约4字符/token
        """
        if not text:
            return 0

        chinese_chars = 0
        english_chars = 0

        for char in text:
            if "\u4e00" <= char <= "\u9fff":  # 中文
                chinese_chars += 1
            elif char.isalnum() or char.isascii():  # 英文或数字
                english_chars += 1

        # 估算
        return int(chinese_chars / 1.5 + english_chars / 4)

    @staticmethod
    def count_messages(messages: List[dict]) -> int:
        """计算消息列表的总token数"""
        total = 0
        for msg in messages:
            content = msg.get("content", "")
            total += TokenCounter.count(content)

            # 加上角色标记的overhead
            total += 4  # ~4 tokens per message

        # 加上格式overhead
        total += 3  # ~3 tokens for formatting

        return total

    @staticmethod
    def truncate(text: str, max_tokens: int, suffix: str = "...") -> str:
        """
        截断文本到指定token数

        Args:
            text: 输入文本
            max_tokens: 最大token数
            suffix: 截断后缀

        Returns:
            截断后的文本
        """
        if not text:
            return ""

        current_tokens = TokenCounter.count(text)

        if current_tokens <= max_tokens:
            return text

        # 二分查找找到合适的截断点
        left, right = 0, len(text)

        while left < right:
            mid = (left + right + 1) // 2
            truncated = text[:mid]
            tokens = TokenCounter.count(truncated)

            if tokens <= max_tokens:
                left = mid
            else:
                right = mid - 1

        # 留出后缀的空间
        suffix_tokens = TokenCounter.count(suffix)
        available_tokens = max_tokens - suffix_tokens

        result = text[:left]
        while TokenCounter.count(result) > available_tokens and result:
            result = result[:-10]

        return result + suffix

    @staticmethod
    def split_by_token(text: str, max_tokens: int, overlap: int = 0) -> List[str]:
        """
        按token数分割文本

        Args:
            text: 输入文本
            max_tokens: 每个片段的最大token数
            overlap: 片段间的重叠token数

        Returns:
            文本片段列表
        """
        if not text:
            return []

        if TokenCounter.count(text) <= max_tokens:
            return [text]

        # 按段落分割
        paragraphs = text.split("\n")
        paragraphs = [p for p in paragraphs if p.strip()]

        if not paragraphs:
            return [TokenCounter.truncate(text, max_tokens)]

        # 贪婪地合并段落
        chunks = []
        current_chunk = ""
        current_tokens = 0

        for para in paragraphs:
            para_tokens = TokenCounter.count(para)

            if current_tokens + para_tokens <= max_tokens:
                current_chunk += ("\n" if current_chunk else "") + para
                current_tokens += para_tokens
            else:
                if current_chunk:
                    chunks.append(current_chunk)

                # 如果单个段落就超过限制，则强制截断
                if para_tokens > max_tokens:
                    chunks.append(TokenCounter.truncate(para, max_tokens))
                    current_chunk = ""
                    current_tokens = 0
                else:
                    current_chunk = para
                    current_tokens = para_tokens

        # 添加最后一个chunk
        if current_chunk:
            chunks.append(current_chunk)

        return chunks
