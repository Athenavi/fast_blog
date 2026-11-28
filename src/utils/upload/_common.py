"""上传链路的共享底层：分片根目录、视频处理并发闸、同步读写小工具。"""

import asyncio
from pathlib import Path



#: 分片上传的临时目录（**绝对路径**）。相对路径取决于进程 CWD，多副本部署时各容器
#: 会写到不同位置，表现为"分片找不到"。生产环境应把它放在共享卷上。
_UPLOAD_CHUNK_ROOT = Path(__file__).resolve().parents[3] / "upload_chunks"



# 视频后处理并发上限：限制同时进行的 ffmpeg 任务数（subprocess.run 阻塞最长可达 60s）
_video_process_semaphore = asyncio.Semaphore(3)




def _write_bytes(path: str, data: bytes):
    """写入二进制文件（供线程池调用）"""
    with open(path, 'wb') as f:
        f.write(data)




def _read_bytes(path: str) -> bytes:
    """读取二进制文件（供线程池调用）"""
    with open(path, 'rb') as f:
        return f.read()
