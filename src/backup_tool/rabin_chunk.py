"""
Rabin指纹滚动哈希分块算法实现
基于内容定义分块（Content-Defined Chunking）

算法原理：
1. 使用滑动窗口计算Rabin多项式哈希
2. 当哈希值满足特定条件时，在此处切分块
3. 切分点由内容决定，相同内容始终产生相同切分点
4. 块大小被限制在[min_chunk, max_chunk]范围内
"""

import struct
from typing import Generator, List, Tuple

DEFAULT_WINDOW_SIZE = 48
DEFAULT_MIN_CHUNK = 4 * 1024
DEFAULT_AVG_CHUNK = 64 * 1024
DEFAULT_MAX_CHUNK = 1 * 1024 * 1024

IRREDUCIBLE_POLY = 0x3DA3358B4DC173  # 64位不可约多项式
POLY_DEGREE = 53
FINGERPRINT_MASK = (1 << POLY_DEGREE) - 1


class RabinChunker:
    """
    Rabin指纹分块器
    
    使用滑动窗口计算Rabin哈希，在内容自然边界处切分块。
    """

    def __init__(
        self,
        window_size: int = DEFAULT_WINDOW_SIZE,
        min_chunk: int = DEFAULT_MIN_CHUNK,
        avg_chunk: int = DEFAULT_AVG_CHUNK,
        max_chunk: int = DEFAULT_MAX_CHUNK,
    ):
        self.window_size = window_size
        self.min_chunk = min_chunk
        self.avg_chunk = avg_chunk
        self.max_chunk = max_chunk
        
        self._breakpoint_mask = avg_chunk - 1
        self._out_table = [0] * 256
        self._mod_table = [0] * 256
        
        self._precompute_tables()

    def _precompute_tables(self) -> None:
        """预计算哈希表以加速滚动哈希计算"""
        degree = POLY_DEGREE
        poly = IRREDUCIBLE_POLY
        
        shift = degree - 8
        for b in range(256):
            h = b << shift
            for _ in range(8):
                if h & (1 << degree):
                    h = (h << 1) ^ poly
                else:
                    h <<= 1
            self._mod_table[b] = h & FINGERPRINT_MASK
        
        window_shift = (self.window_size * 8) % degree
        for b in range(256):
            h = b
            for _ in range(window_shift):
                if h & (1 << degree):
                    h = (h << 1) ^ poly
                else:
                    h <<= 1
            self._out_table[b] = h & FINGERPRINT_MASK

    def _mod_mult(self, a: int, b: int) -> int:
        """多项式乘法模不可约多项式"""
        result = 0
        degree = POLY_DEGREE
        poly = IRREDUCIBLE_POLY
        
        a = a & FINGERPRINT_MASK
        b = b & FINGERPRINT_MASK
        
        while b:
            if b & 1:
                result ^= a
            a <<= 1
            if a & (1 << degree):
                a ^= poly
            b >>= 1
        
        return result & FINGERPRINT_MASK

    def chunk_data(self, data: bytes) -> List[bytes]:
        """
        将数据切分成块列表
        
        Args:
            data: 输入数据字节串
            
        Returns:
            块列表，每个元素是一个字节块
        """
        return list(self._chunk_generator(data))

    def chunk_data_with_boundaries(self, data: bytes) -> List[Tuple[int, int, int]]:
        """
        切分数据并返回块的边界信息
        
        Args:
            data: 输入数据字节串
            
        Returns:
            列表，每个元素是(offset, length, fingerprint)元组
        """
        chunks = []
        offset = 0
        
        for chunk in self._chunk_generator(data):
            length = len(chunk)
            fp = self._compute_fingerprint(chunk)
            chunks.append((offset, length, fp))
            offset += length
        
        return chunks

    def _chunk_generator(self, data: bytes) -> Generator[bytes, None, None]:
        """
        分块生成器，逐个产出数据块
        
        Args:
            data: 输入数据字节串
            
        Yields:
            数据块（字节串）
        """
        data_len = len(data)
        
        if data_len == 0:
            return
        
        if data_len <= self.min_chunk:
            yield data
            return
        
        window = self.window_size
        min_size = self.min_chunk
        max_size = self.max_chunk
        mask = self._breakpoint_mask
        
        hash_val = 0
        pos = 0
        chunk_start = 0
        
        window_bytes = bytearray(window)
        window_idx = 0
        
        for _ in range(min(window, data_len)):
            b = data[pos]
            window_bytes[window_idx] = b
            
            hash_val = (hash_val << 8) | b
            if hash_val & (1 << POLY_DEGREE):
                hash_val = (hash_val ^ IRREDUCIBLE_POLY) & FINGERPRINT_MASK
            
            pos += 1
            window_idx = (window_idx + 1) % window
        
        while pos < data_len:
            current_size = pos - chunk_start
            
            if current_size >= max_size:
                yield data[chunk_start:pos]
                chunk_start = pos
                hash_val = 0
                
                fill_len = min(window, data_len - pos)
                for i in range(fill_len):
                    b = data[pos + i]
                    window_bytes[i] = b
                    hash_val = (hash_val << 8) | b
                    if hash_val & (1 << POLY_DEGREE):
                        hash_val = (hash_val ^ IRREDUCIBLE_POLY) & FINGERPRINT_MASK
                pos += fill_len
                window_idx = fill_len % window
                continue
            
            if current_size >= min_size and (hash_val & mask) == 0:
                yield data[chunk_start:pos]
                chunk_start = pos
                hash_val = 0
                
                fill_len = min(window, data_len - pos)
                for i in range(fill_len):
                    b = data[pos + i]
                    window_bytes[i] = b
                    hash_val = (hash_val << 8) | b
                    if hash_val & (1 << POLY_DEGREE):
                        hash_val = (hash_val ^ IRREDUCIBLE_POLY) & FINGERPRINT_MASK
                pos += fill_len
                window_idx = fill_len % window
                continue
            
            b = data[pos]
            out_byte = window_bytes[window_idx]
            window_bytes[window_idx] = b
            window_idx = (window_idx + 1) % window
            
            hash_val = ((hash_val ^ self._out_table[out_byte]) << 8) | b
            if hash_val & (1 << POLY_DEGREE):
                hash_val = (hash_val ^ IRREDUCIBLE_POLY) & FINGERPRINT_MASK
            
            pos += 1
        
        if chunk_start < data_len:
            yield data[chunk_start:]

    def _compute_fingerprint(self, data: bytes) -> int:
        """计算数据的Rabin指纹"""
        h = 0
        for b in data:
            h = ((h << 8) | b) & FINGERPRINT_MASK
            if h & (1 << POLY_DEGREE):
                h ^= IRREDUCIBLE_POLY
        return h & FINGERPRINT_MASK


def chunk_file(
    filepath: str,
    chunker: RabinChunker = None,
    buffer_size: int = 10 * 1024 * 1024,
) -> Generator[bytes, None, None]:
    """
    流式分块大文件
    
    Args:
        filepath: 文件路径
        chunker: RabinChunker实例，默认使用配置
        buffer_size: 读取缓冲区大小
        
    Yields:
        数据块（字节串）
    """
    if chunker is None:
        chunker = RabinChunker()
    
    with open(filepath, 'rb') as f:
        leftover = b''
        
        while True:
            buf = f.read(buffer_size)
            if not buf:
                if leftover:
                    for chunk in chunker.chunk_data(leftover):
                        yield chunk
                break
            
            data = leftover + buf
            chunks = chunker.chunk_data(data)
            
            if len(buf) == buffer_size and chunks:
                for chunk in chunks[:-1]:
                    yield chunk
                leftover = chunks[-1]
            else:
                for chunk in chunks:
                    yield chunk
                leftover = b''
